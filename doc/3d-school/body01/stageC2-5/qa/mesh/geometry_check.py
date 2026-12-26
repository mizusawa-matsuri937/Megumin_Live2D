"""C2-5: static mesh checks with no file writes outside this folder.
Consumes labelled world-space triangle NPZs, one object or several face groups per file.
Previous C2 routines are imported read-only. Compiler and reports use this directory.
"""
from pathlib import Path
from itertools import combinations
import argparse,sys,hashlib,json,tempfile,re
import adaptive
import numpy as np
sys.dont_write_bytecode=True
D=Path(__file__).resolve().parent
STAGE=D.parents[1]
BODY=STAGE.parent
OLD=BODY/'stageC2-4/qa/geometry'
sys.path.insert(0,str(OLD))
from pair import Engine as BaseEngine, Object, sha,exact
from inspect_surfaces import shell_check,trace_outside,cuts_near,adjacency
exact.D=D

class Engine(BaseEngine):
    def __init__(self):
        self.tmp=tempfile.TemporaryDirectory(dir=D)
        folder=Path(self.tmp.name)
        self.original=exact.compile_test
        self.compiled=self.original(folder)
        # Only one compilation per process. The executing code lives in this folder.
        exact.compile_test=lambda previous_call_scratch: self.compiled
        src=exact.source.read_text()
        assert hashlib.sha256(src.encode()).hexdigest()=='c57e0683f6454fc86454f787913bdb4fde078944d8c439a66e5f9509f10df570'
        s=src[src.index('using std::array;'):src.index('struct Node')]
        s=s.replace('using Pt=array<int32_t,3>;','using Pt=array<int64_t,3>;')
        s=s.replace('using V=array<i64,3>;','using V=array<i128,3>;')
        s=s.replace('i64 l=cross','i128 l=cross')
        self.app=str(folder/'compare')
        adaptive.compile_pair(src,str(folder),OLD/'clearance.cpp',self.app,s)
    def __exit__(self,*args):
        exact.compile_test=self.original
        super().__exit__(*args)

def load_npz(path,label,split=None):
    fp=path.resolve()
    assert fp.is_relative_to(STAGE) and fp.suffix.lower()=='.npz'
    with np.load(fp,allow_pickle=False) as a:
        p=a['verts'];f=a['faces']
        assert p.ndim==2 and p.shape[1]==3 and np.isfinite(p).all()
        assert f.ndim==2 and f.shape[1]==3 and np.issubdtype(f.dtype,np.integer)
        assert f.min()>=0 and f.max()<len(p)
        ids=a['face_ids'] if 'face_ids' in a else np.arange(len(f))
        zone=a['zone'] if 'zone' in a else None
        obj=Object(label,p,f,ids=ids,zone=zone)
        if split and split in a:
            code=a[split]
            assert code.shape==(len(f),)
            groups={f'{label}.{k}':np.flatnonzero(code==k) for k in np.unique(code)}
            out={name:rename(obj.subset(code==k),name) for name,k in zip(groups,np.unique(code))}
        else:
            groups={label:np.arange(len(f))}
            out={label:obj}
        if 'uv' in a:
            uv=a['uv']
            if uv.ndim==2 and uv.shape==(len(p),2):uv=uv[f]
            if uv.shape==(len(f),3,2):
                for name,rows in groups.items():
                    values=uv[rows].astype(float)
                    x,y=(values[:,1:]-values[:,0:1]).transpose(1,0,2)
                    area=(x[:,0]*y[:,1]-x[:,1]*y[:,0])*.5
                    out[name].uv_stats=dict(finite=bool(np.isfinite(values).all()),zero_area=int((area==0).sum()),
                        min_area=float(np.abs(area).min()),absolute_area_sum=float(np.abs(area).sum()),
                        bounds=[values.min((0,1)).tolist(),values.max((0,1)).tolist()])
        return out

def rename(obj,name):
    obj.name=name
    return obj

def flat_filter(obj):
    ok=np.empty(len(obj.f),bool)
    for i in range(0,len(obj.f),120000):
        a,b,c=obj.p[obj.f[i:i+120000].T].astype(float)
        ok[i:i+len(a)]=np.any(np.cross(b-a,c-a)!=0,axis=1)
    assert ok.any()
    return obj if ok.all() else obj.subset(ok)

def sample_containment(a,b):
    # A few points per source surface, not a proof for disconnected or open meshes.
    out=[]
    for row in np.unique(np.linspace(0,len(a.f)-1,min(5,len(a.f)),dtype=int)):
        for bary in ((.3234209,.2510731,.425506),(.183649,.723614,.092737)):
            point=np.array(bary)@a.p[a.f[row]]
            ans=trace_outside(b,point)
            if ans is not None:
                ans['face']=a.ident(row);out.append(ans);break
    return dict(inside=sum(not row['outside'] for row in out),tested=len(out),samples=out)

def close_pair(engine,a,b,closed=None):
    # Keep all large-object faces capable of improving the reported minimum.
    # An omitted axis-disjoint box is >= margin from the other object's AABB.
    margin=.02
    inputs=[a,b]
    filtered=[a,b]
    for i,mesh in enumerate(inputs):
        if len(mesh.f)>850000 and len(inputs[1-i].f)<len(mesh.f):
            crop=cuts_near(mesh,inputs[1-i].p,margin=margin)
            if crop is not None:filtered[i]=crop
    out=engine.collide(*filtered)
    if out['min_gap_BU']>=margin and inputs!=filtered:out=engine.collide(*inputs)
    elif inputs!=filtered:out['lower_bound_on_omitted_BU']=margin
    if out['contact_pairs']==0 and closed:
        for i,obj in enumerate(inputs):
            if closed[i] and obj.p.min(0).shape==(3,):
                peer=inputs[1-i]
                if np.all(obj.p.max(0)>=peer.p.min(0)) and np.all(obj.p.min(0)<=peer.p.max(0)):
                    out.setdefault('containment_samples',{})[peer.name+'_in_'+obj.name]=sample_containment(peer,obj)
    return out

def run(items,engine,do_self=True,do_pairs=True):
    report=dict(self_checks={},pair_checks=[])
    closed={}
    valid={}
    for name,obj in items.items():
        valid[name]=flat_filter(obj)
        if do_self:
            item=adaptive.checked_shell(engine,exact,obj,shell_check)
            item['bounds_xyz']=[obj.p.min(0).tolist(),obj.p.max(0).tolist()]
            item['zero_examples']=[]
            if item['zero_area']:
                fids=np.setdiff1d(obj.ids,valid[name].ids) if obj.ids is not None else []
                item['zero_examples']=list(map(int,fids[:10]))
            if hasattr(obj,'uv_stats'):item['uv']=obj.uv_stats
            top=item['topology']
            if not item['zero_area'] and not item['duplicate_faces'] and not top['same_direction_pairs'] and max(top['edge_incidence'])<=2:
                from boundary import establish
                try:item['edge_loops']=establish(obj)
                except AssertionError:item['edge_loops']={'warning':'Found branching open boundary or incompatible winding'}
            report['self_checks'][name]=item
            t=item['topology'];closed[name]=t['with_open_boundary']==0 and set(t['edge_incidence'])=={2}
            print(name,'triangles',len(obj.f),'shells',t['components'],'edge incidence',t['edge_incidence'],'winding',t['same_direction_pairs'],
                  'flat',item['zero_area'],'duplicate',item['duplicate_faces'],'self',item['self']['abnormal_pairs'],flush=True)
        else:closed[name]=False
    if do_pairs:
        for a,b in combinations(valid,2):
            row=close_pair(engine,valid[a],valid[b],(closed[a],closed[b]))
            report['pair_checks'].append(row)
            print(a,b,'touch/overlap/cross',row['touch'],row['coplanar_overlap'],row['crossings'],
                  'min distance',row['min_gap_BU'],'inside_samples',sum(s['inside'] for s in row.get('containment_samples',{}).values()),flush=True)
    return report

def smoke():
    # Distinct, overlapping, touching, passing-through, and completely enclosed shapes.
    a=np.array([[0,0,0],[2,0,0],[0,2,0]],float)
    t=np.array([[0,1,2]])
    A=Object('one',a,t)
    with Engine() as e:
        for p,gap,kind in [(a+[.1,.2,1],1.,None),(a+[.1,.2,0],0.,'coplanar_overlap'),
            (a+[2.,0.,0.],0.,'touch'),([[.1,.1,1],[.1,.1,-1],[.5,.6,0]],0.,'crossings'),
            ([[1.,-1.,.01],[1.,.5,.01],[1.,.4,2]],.01,None),([[1.5,1.5,0],[3,1.5,1],[1.5,3,1]],np.sqrt(.5),None)]:
            r=close_pair(e,A,Object('two',p,t))
            assert abs(gap-r['min_gap_BU'])<1.e-8 and (not kind or r[kind]==1),r
        v=np.r_[a,[[0,0,2]]]
        f=np.array([[0,2,1],[0,1,3],[1,2,3],[0,3,2]])
        r=run(dict(shell=Object('shell',v,f),inside=Object('inside',v*.15+.2,f)),e)
        assert r['pair_checks'][0]['containment_samples']['inside_in_shell']['inside']==4
        crossing=Object('cross',np.r_[a,[[.1,.1,1],[.1,.1,-1],[.5,.6,0]]],np.r_[t,t+3])
        s=shell_check(crossing)
        assert s['self']['abnormal_pairs']==1 and s['topology']['components']==2
        # This nonzero ordinate is far below a standard fixed-point grid.
        p=np.array([[1.e-24,0,0],[1,0,0],[0,1,0],[.1,.1,1],[.1,.1,-1],[.5,.6,0]],np.float32)
        test=Object('wide',p,np.r_[t,t+3])
        r=adaptive.checked_shell(e,exact,test,shell_check)
        assert r['self']['abnormal_pairs']==1
        assert close_pair(e,Object('x',p[:3],t),Object('y',p[3:],t))['crossings']==1
    print('All synthetic tests passed, no candidate or model files written.')

def main():
    cmd=argparse.ArgumentParser()
    cmd.add_argument('sources',nargs='*',help='Optional label=relative_path.npz')
    cmd.add_argument('--smoke',action='store_true')
    cmd.add_argument('--split',default=None)
    cmd.add_argument('--no-self',action='store_true')
    cmd.add_argument('--no-pairs',action='store_true')
    cmd.add_argument('--tag',default='surface')
    args=cmd.parse_args()
    if args.smoke:return smoke()
    if not args.sources or args.no_self and args.no_pairs:cmd.error('Supply at least one NPZ and at least one kind of check.')
    assert re.fullmatch('[a-zA-Z0-9_-]+',args.tag)
    files={};items={};paths={}
    for raw in args.sources:
        label,_,path=raw.rpartition('=')
        p=Path(path).resolve()
        assert p.is_relative_to(STAGE) and p.is_file()
        if not label:label=p.stem
        assert label not in files
        paths[label]=p
        files[label]=dict(file=str(p.relative_to(STAGE)),sha256=sha(p))
        objects=load_npz(p,label,args.split)
        assert not set(items)&set(objects)
        items.update(objects)
    with Engine() as e:result=run(items,e,not args.no_self,not args.no_pairs)
    assert all(sha(p)==files[n]['sha256'] for n,p in paths.items())
    report=dict(inputs=files,split=args.split,precision='Blender world XYZ float32. Exact triangle predicates and double-precision surface distances.',**result)
    key=hashlib.sha256(json.dumps([files,args.split,args.no_self,args.no_pairs],sort_keys=True).encode()).hexdigest()[:12]
    out=D/(args.tag+'_'+key+'.json')
    out.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    print('Recorded',out.name)
if __name__=='__main__':main()

