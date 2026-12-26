"""Run standalone contact checks over the complete left H02-S and G02 exports."""
import sys, hashlib, tempfile, os, json, time, subprocess
from pathlib import Path
import numpy as np
sys.dont_write_bytecode=True
here=Path(__file__).resolve().parent
E=here.parents[1]
body=E.parents[1]/'body01'
sys.path[:0]=[str(E/'src'),str(body/'stageC2-4/qa/geometry')]
import hand
import pair
pair.exact.D=here
# Compile the unchanged C2-4 double distance / exact contact routine entirely in E01.
class Engine(pair.Engine):
    def __init__(self):
        self.tmp=tempfile.TemporaryDirectory(dir=here)
        tmp=Path(self.tmp.name)
        header=pair.exact.source.read_text()
        assert hashlib.sha256(header.encode()).hexdigest()=='c57e0683f6454fc86454f787913bdb4fde078944d8c439a66e5f9509f10df570'
        text=header[header.index('using std::array;'):header.index('struct Node')]
        text=text.replace('using Pt=array<int32_t,3>;','using Pt=array<int64_t,3>;')
        text=text.replace('using V=array<i64,3>;','using V=array<i128,3>;')
        text=text.replace('i64 l=cross','i128 l=cross')
        (tmp/'sat.hpp').write_text(text)
        self.app=str(tmp/'compare')
        subprocess.run(['clang++','-std=c++20','-O3','-I',str(tmp),str(pair.D/'clearance.cpp'),'-o',self.app],
                       env={**os.environ,'TMPDIR':str(tmp)},check=True)

def info(x):return hashlib.sha256(np.ascontiguousarray(x).tobytes()).hexdigest()
def selfcheck(obj):
    p=obj.p
    index=np.lexsort((p[:,2],p[:,1],p[:,0]))
    q=np.r_[True,(p[index][1:]!=p[index][:-1]).any(1)]
    weld=np.empty(len(p),'u4');weld[index]=q.cumsum()-1
    points=p[index[q]];tri=weld[obj.f]
    a=0;vol=0.;amin=1.
    for i in range(0,len(tri),80000):
        p0,p1,p2=points[tri[i:i+80000].T].astype(float)
        n=np.cross(p1-p0,p2-p0)
        areas=np.linalg.norm(n,axis=1)*.5
        a+=int(np.count_nonzero(areas==0))
        vol+=float((n*p0).sum()/6)
        amin=min(amin,float(areas.min()))
    print(obj.name,'faces',len(tri),'signed vol',vol,'flat',a,flush=True)
    out=dict(vertices=len(obj.p),unique=len(points),faces=len(tri),zero_area=a,min_area=amin,signed_volume=vol)
    if a==0:
        result=pair.exact.sat(points,tri,np.zeros(3))
        for block in result['examples'].values():
            for ex in block['largest_bbox_pairs']:
                x,y,z=ex.pop('blender_overlap_box_center');ex['world']=[x,z,-y]
        out['self']=result
        print(obj.name,'abnormal',result['abnormal_pairs'],flush=True)
    return out
def rodtest(p,f,P,c,u,r):
    # The norm in the plane perpendicular to axis is minimized over each triangle.
    # Distinct cases are projected edges, vertices and an enclosed axis.
    u=u/np.linalg.norm(u)
    v=p.astype(float)-c
    v-=np.outer(v@u,u)
    distances=np.linalg.norm(v,axis=1)
    digit=np.searchsorted([-.11,-.049,.016,.091],P[:,1])
    region=np.where((P[:,2]>.4)|((digit!=4)&(P[:,2]>.332)),5,digit)
    gaps=np.full(6,1.)
    ids=np.full(6,-1)
    vertical=0
    for j in range(0,len(f),80000):
        g=f[j:j+80000]
        # Exact broad phase lower bound via vertex radius and longest edge.
        a,b,d=v[g.T]
        edge=max(np.linalg.norm(b-a,axis=1).max(),np.linalg.norm(d-b,axis=1).max(),np.linalg.norm(a-d,axis=1).max())
        if distances[g].min()>r+edge+.035:continue
        mesh=np.stack([a,b,d],axis=1)
        seg=np.roll(mesh,-1,axis=1)-mesh
        w=np.clip(-(mesh*seg).sum(2)/np.maximum(1e-30,(seg*seg).sum(2)),0.,1.)
        near=mesh+seg*w[:,:,None]
        gap=np.sqrt((near*near).sum(2).min(1))-r
        if (gap<=edge-r).any():
            tri=mesh[gap<=edge-r]
            signs=(np.cross(tri,np.roll(tri,-1,axis=1))@u)
            vertical+=int(np.count_nonzero((signs>0).all(1)|(signs<0).all(1)))
        reg=region[g[:,0]]
        for k in np.unique(reg):
            b=np.flatnonzero(reg==k)
            z=b[np.argmin(gap[b])]
            if gap[z]<gaps[k]:gaps[k]=gap[z];ids[k]=j+z
    return dict(min_gap_BU=float(gaps.min()),axis_hits=vertical,by_region={k:dict(gap_BU=float(q),face=int(v)) for k,q,v in zip(['little','ring','middle','index','thumb','palm'],gaps,ids) if v>=0})
def run(pose,tag,checks):
    data=np.load(E/'work/hand.npz')
    H,G,HF,GF,L,LG=(data[k] for k in ['H','G','HF','GF','L','LG'])
    L=L.astype(float);LG=LG.astype(float)
    start=time.monotonic()
    h,g,table=hand.deform(H,G,pose)
    print('deform seconds',round(time.monotonic()-start,3),flush=True)
    out={'native':table,'source_h_sha256':info(H),'source_g_sha256':info(G),'per_pose':{
        name:dict(native_float32_sha256=info(o),stationary_wrist_z_from=.535,
            stationary_vertices=int((p[:,2]>=.535).sum()),
            stationary_exact=bool(np.array_equal(p[p[:,2]>=.535],o[p[:,2]>=.535]))) for name,p,o in [('H',H,h),('G',G,g)]}}
    def world(p,m):return (p.astype(float)@m[:3,:3].T+m[:3,3]).astype('f')
    obj=pair.Object
    A=obj('H02-S',world(h,L),HF[:,::-1])
    B=obj('G02',world(g,LG),GF[:,::-1])
    path=here/(tag+'_'+pose+'.json')
    def save():
        path.write_text(json.dumps(out,indent=2,ensure_ascii=False)+'\n')
    if 'rod' in checks and pose=='rod':
        c=L[:3,:3]@table['center']+L[:3,3];u=L[:3,:3]@table['axis']
        r=table['radius']*np.linalg.norm(u)
        out['cylinder']={'center_BU':c.tolist(),'axis':(u/np.linalg.norm(u)).tolist(),
            'radius_BU':float(r),'length_BU':float(table['length']*np.linalg.norm(u)),
            'tests':{o.name:rodtest(o.p,o.f,p,c,u,r) for o,p in [(A,H),(B,G)]}}
        print('rod',out['cylinder']['tests'],flush=True)
        save()
    if 'pair' in checks:
        with Engine() as engine:
            result=engine.collide(A,B)
        out['hand_glove']=result
        print('contacts',result.get('contact_pairs'),'gap',result['min_gap_BU'],flush=True)
        save()
    if 'self' in checks:
        for o in [B,A]:
            out[o.name]=selfcheck(o)
            save()
    save()
    print('elapsed',round(time.monotonic()-start,2),flush=True)
if __name__=='__main__':
    if sys.argv[1] not in {'open','half','rod'}:
        raise ValueError('Expected a supported snapshot name.')
    run(sys.argv[1],sys.argv[2] if len(sys.argv)>2 else 'recheck',sys.argv[3:] or ['rod','pair','self'])
