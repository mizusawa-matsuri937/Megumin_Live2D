"""Read-only H02 candidate QA. All temporary files and reports stay beside this script."""
from pathlib import Path
import argparse,hashlib,json,sys,struct
import numpy as np
sys.dont_write_bytecode=True
D=Path(__file__).resolve().parent
ROOT=D.parents[1]
SRC=ROOT.parent/'stageC2-3/compatible/H02_blender.glb'
BASE='1626b1cd4c52773f34f5990d37a101d2c121914f6e2bb3a1d3b2364a459e9db5'
from exact import sat
sys.path.insert(0,str(ROOT.parent/'stageC2-3/analysis'))
from check import Cuts

def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

class Mesh:
    def __init__(self,p):
        self.path=p
        self.sha=sha(p)
        with p.open('rb') as f:
            magic,v,size,n,tag=struct.unpack('<4sIII4s',f.read(20))
            assert magic==b'glTF' and v==2 and size==p.stat().st_size and tag==b'JSON'
            self.g=g=json.loads(f.read(n))
            assert f.read(8)[4:]==b'BIN\0'
            start=f.tell()
        self.mem=np.memmap(p,dtype='u1',mode='r')
        def array(key):
            a=g['accessors'][key];b=g['bufferViews'][a['bufferView']]
            assert not a.get('sparse') and b['buffer']==0
            n={'VEC3':3,'VEC2':2,'SCALAR':1}[a['type']]
            t=np.dtype({5126:'<f4',5125:'<u4',5123:'<u2'}[a['componentType']])
            return np.ndarray((a['count'],n),dtype=t,buffer=self.mem,
                              offset=start+b.get('byteOffset',0)+a.get('byteOffset',0),
                              strides=(b.get('byteStride',n*t.itemsize),t.itemsize))
        node,=g['nodes']
        assert not set(node)&{'matrix','scale','rotation'}
        self.t=np.array(node.get('translation',[0.,0.,0.]))
        prim,=g['meshes'][node['mesh']]['primitives']
        assert prim.get('mode',4)==4
        self.f=array(prim['indices']).reshape(-1,3)
        self.p,self.n,self.uv=[array(prim['attributes'][key]) for key in ('POSITION','NORMAL','TEXCOORD_0')]
        assert self.p.dtype==np.float32 and len(self.n)==len(self.uv)==len(self.p) and self.f.max()<len(self.p)
        assert all(np.isfinite(a).all() for a in [self.n,self.uv,self.p])
        self.maps=[]
        for im in g['images']:
            b=g['bufferViews'][im['bufferView']];s=start+b.get('byteOffset',0)
            self.maps.append(hashlib.sha256(self.mem[s:s+b['byteLength']]).hexdigest())

def identical(a,b):
    return a.shape==b.shape and a.dtype==b.dtype and np.array_equal(a.view('u1'),b.view('u1'))

def normalized(x):
    d=np.linalg.norm(x,axis=1)
    return x/np.maximum(d,1.e-100)[:,None],d

def dot(a,b):return np.einsum('ij,ij->i',a,b)

def direction_check(base,new):
    n=len(base.f);good=np.empty(n,dtype=bool);wrong=[];zero=[];severe=[];min_cos=1.
    base_conflict=conflict=0
    area=before_vol=after_vol=0.
    ratio_min=np.inf;ratio_max=-np.inf
    for i in range(0,n,90000):
        tri=base.f[i:i+90000]
        def read_mesh(mesh):
            a,b,c=mesh.p[tri.T].astype(float)
            normals=np.cross(b-a,c-a)
            face_unit,double_area=normalized(normals)
            v=dot(a,normals).sum()/6
            shading=mesh.n[tri].astype(float).mean(1)
            clash=int((dot(normals,shading)<0).sum())
            return face_unit,double_area,v,clash
        f0,s0,v0,w0=read_mesh(base)
        f1,s1,v1,w1=read_mesh(new)
        before_vol+=v0;after_vol+=v1
        base_conflict+=w0;conflict+=w1
        good[i:i+len(tri)]=s1>0
        area+=.5*s1.sum()
        ratios=s1/s0;cos=dot(f0,f1)
        ratio_min=min(ratio_min,ratios.min());ratio_max=max(ratio_max,ratios.max())
        min_cos=min(min_cos,float(cos.min()))
        wrong.extend((i+np.flatnonzero((cos<=0)&(s1>0))).tolist())
        severe.extend((i+np.flatnonzero((cos<.5)&(s1>0))).tolist())
        zero.extend((i+np.flatnonzero(s1==0)).tolist())
    def sample(ids):
        records=[]
        for j in ids[:16]:
            xyz=(new.p[base.f[j]].astype(float).mean(0)+new.t)[[0,2,1]]*[1,-1,1]
            records.append(dict(face=j,blender_xyz=xyz.tolist()))
        return records
    norms=np.linalg.norm(new.n,axis=1)
    return dict(area_BU2=float(area),base_volume_BU3=float(before_vol),new_volume_BU3=float(after_vol),
                face_area_ratio_min_max=[float(ratio_min),float(ratio_max)],
                zero_area=len(zero),zero_examples=sample(zero),
                rotated_at_least_90=len(wrong),large_turn_examples=sample(wrong),rotated_over_60=len(severe),
                max_angle_deg=float(np.degrees(np.arccos(np.clip(min_cos,-1.,1.)))),
                supplied_normal_length_min_max=[float(norms.min()),float(norms.max())],
                averaged_shading_normal_opposes_face=dict(base=base_conflict,candidate=conflict)),good

def weld(mesh):
    p=mesh.p
    ix=np.lexsort((p[:,2],p[:,1],p[:,0]))
    same=np.all(p[ix[1:]]==p[ix[:-1]],axis=1)
    raw=ix[np.r_[True,~same]]
    gid=np.empty(len(p),np.uint32);gid[ix]=np.r_[True,~same].cumsum()-1
    return raw,gid,ix[1:][same],ix[:-1][same]

def fingers(local,faces,t):
    p=(local.astype(float)+t)[:,[0,2,1]]*[1,-1,1]
    cutter=Cuts(p,faces)
    L=.6113484191894533 # fixed H02 baseline; samples stay at the original anatomical heights
    tests={}
    for k in (.28,.324,.36,.40,.442,.55,.8,1.):
        z=k*L
        try:
            loops=sorted(cutter.horizontal(z),key=lambda p:p[:,0].mean())
        except AssertionError:
            loops=sorted(cutter.horizontal(z+1.e-8),key=lambda p:p[:,0].mean());z+=1.e-8
        b=np.array([np.r_[q.min(0),q.max(0)] for q in loops])
        tests[str(k)]=dict(z=z,loops=len(b),width_y=(b[:,2]-b[:,0]).round(8).tolist(),
                           thickness_x=(b[:,3]-b[:,1]).round(8).tolist(),
                           gaps_over_baseline_L=((b[1:,0]-b[:-1,2])/L).round(7).tolist())
    return tests

def analyze(path,skip_sat=False):
    a=Mesh(SRC);b=Mesh(path)
    assert a.sha==BASE
    invariants=dict(index_bytes=identical(a.f,b.f),uv_bytes=identical(a.uv,b.uv),same_vertex_count=len(a.p)==len(b.p),
                    image_bytes=a.maps==b.maps,same_translation=bool(np.array_equal(a.t,b.t)),
                    same_materials=a.g['materials']==b.g['materials'],same_textures=a.g['textures']==b.g['textures'])
    report=dict(file=path.name,sha256=b.sha,H02_sha256=a.sha,triangles=len(b.f),vertices=len(b.p),invariants=invariants)
    if not invariants['index_bytes'] or not invariants['same_vertex_count']:
        report['status']='index or vertex layout changed; row-wise comparison invalid'
        return report
    ids,imap,pair1,pair2=weld(a)
    new_ids,new_map,q1,q2=weld(b)
    split=np.linalg.norm(b.p[pair1].astype(float)-b.p[pair2],axis=1)
    merges=imap[q1]!=imap[q2]
    delta=np.linalg.norm(b.p.astype(float)-a.p,axis=1)
    report['position_equivalence']=dict(unique_base=len(ids),unique_new=len(new_ids),
        original_seam_pairs_split=int((split>0).sum()),largest_seam_split_BU=float(split.max(initial=0)),
        new_coincidences=int(merges.sum()),changed_rows=int((delta>0).sum()),max_displacement_BU=float(delta.max()))
    print(path.name,'Invariants',invariants,report['position_equivalence'],flush=True)
    stats,good=direction_check(a,b)
    print('Faces',stats['zero_area'],stats['rotated_at_least_90'],stats['max_angle_deg'],stats['face_area_ratio_min_max'],flush=True)
    report['orientation']=stats
    changed=np.any(split>0) or np.any(merges)
    t=new_map[b.f]
    positions=b.p[new_ids]
    del a,delta,pair1,pair2,q1,q2,ids,imap,new_map,new_ids
    assert sha(path)==b.sha
    if not changed and good.all():
        report['topology']='H02 incidence unchanged, inherited closed single surface'
        report['horizontal_sections']=fingers(positions,t,b.t)
    elif changed:
        report['topology']='Spatial incidence differs from H02'
    if not skip_sat:
        face_ids=None
        if not good.all():
            t=t[good];face_ids=np.flatnonzero(good)
        if changed:
            key=np.sort(t,axis=1);idx=np.lexsort((key[:,2],key[:,1],key[:,0]))
            duplicates=idx[1:][(key[idx[1:]]==key[idx[:-1]]).all(1)]
            report['coincident_triangles']=len(duplicates)
            if len(duplicates):
                keep=np.ones(len(t),bool);keep[duplicates]=False
                face_ids=np.flatnonzero(keep) if face_ids is None else face_ids[keep]
                t=t[keep]
            del key,idx
        report['intersections']=sat(positions,t,b.t,face_ids)
        print('Abnormal contacts',report['intersections']['abnormal_pairs'],flush=True)
    assert sha(path)==b.sha
    return report

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('candidate',type=Path,nargs='*')
    ap.add_argument('--baseline',action='store_true')
    ap.add_argument('--fast',action='store_true',help='Only geometry and preserved-data checks, no intersection result')
    args=ap.parse_args()
    paths=([SRC] if args.baseline else [])+args.candidate
    if not paths:ap.error('Supply a GLB candidate or --baseline')
    for path in paths:
        p=path.resolve()
        assert (p==SRC or p.is_relative_to(ROOT)) and p.suffix.lower()=='.glb'
        report=analyze(p,args.fast)
        out=D/(p.stem+('_fast' if args.fast else '')+'.json')
        out.write_text(json.dumps(report,indent=2)+'\n')
        print('Recorded',out.name)

if __name__=='__main__':main()

