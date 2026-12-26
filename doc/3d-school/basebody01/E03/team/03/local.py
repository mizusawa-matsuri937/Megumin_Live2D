"""Offline-only N01 local fixtures. BVH source is copied into a disposable team folder."""
from pathlib import Path
import runpy,shutil,tempfile,os,json,hashlib
from functools import lru_cache
import numpy as np
from scipy.spatial.transform import Rotation
from neck import B,R,G,BONES,PIVOTS,SHARES

HERE=Path(__file__).resolve().parent
@lru_cache(None)
def mesh_class():
    src=B.parent/'assembly02/research/collision'
    assert hashlib.sha256((src/'tri.cpp').read_bytes()).hexdigest()==json.loads((R/'qa/hair.json').read_text())['triangle_kernel_sha256']
    with tempfile.TemporaryDirectory(prefix='build-',dir=HERE) as tmp:
        tmp=Path(tmp)
        for name in ['geom.py','tri.cpp']: shutil.copyfile(src/name,tmp/name)
        keys=('TMPDIR','TMP','TEMP','CLANG_MODULE_CACHE_PATH')
        old={k:os.getenv(k) for k in keys}
        try:
            for k in keys: os.environ[k]=str(tmp)
            os.environ[keys[-1]]=str(tmp/'clang-cache')
            return runpy.run_path(str(tmp/'geom.py'))['Mesh']
        finally:
            for k,v in old.items():
                if v is None: os.environ.pop(k,None)
                else: os.environ[k]=v

def rotate(w,pivot):
    m=np.eye(4)
    m[:3,:3]=Rotation.from_rotvec(w,degrees=True).as_matrix()
    m[:3,3]=pivot-m[:3,:3]@pivot
    return m

def matrices(angles,shares=SHARES):
    m=[np.eye(4)]
    for v,p in zip(np.asarray(angles)*shares,PIVOTS):
        m.append(m[-1]@rotate(v,p))
    return np.array(m)

def transform(m,v): return v@m[:3,:3].T+m[:3,3]

def dual(v,w,m):
    """Unit DQ blend in world coordinates, normalized at output."""
    q=Rotation.from_matrix(m[:,:3,:3]).as_quat(canonical=True)
    t=m[:,:3,3]
    d=np.c_[q[:,3:]*t+np.cross(t,q[:,:3]),-np.sum(t*q[:,:3],axis=1)]
    z=w@np.c_[q,d]
    a,s,b,h=z[:,:3],z[:,3:4],z[:,4:7],z[:,7:8]
    u=s*b-h*a+np.cross(a,b)
    return v+(2.*np.cross(a,np.cross(a,v)+s*v)+u)/np.sum(z[:,:4]**2,axis=1,keepdims=True)

def linear(v,w,m):
    out=np.zeros_like(v,dtype=float)
    for i,a in enumerate(m): out+=w[:,i:i+1]*transform(a,v)
    return out

def normals(v,f):
    a,b,c=v[f].transpose(1,0,2)
    return np.cross(b-a,c-a)

def lengths(v,f):
    a,b,c=v[f].transpose(1,0,2)
    return np.stack([np.linalg.norm(a-b,axis=1),np.linalg.norm(b-c,axis=1),np.linalg.norm(c-a,axis=1)],axis=1)

def check(v,f,v0,m,w):
    n=normals(v,f)
    area=np.linalg.norm(n,axis=1)
    base=normals(v0,f)
    area0=np.linalg.norm(base,axis=1)
    r=area/area0
    e=lengths(v,f)/lengths(v0,f)
    # Compare normals after removing the mixed rigid rotation for each face.
    mix=w[f].mean(1)
    rot=m.copy();rot[:,:3,3]=0
    ref=dual(base,mix,rot)
    cos=np.sum(ref*n,axis=1)/np.maximum(1.e-20,area*area0)
    return dict(min_area_BU2=float(area.min()/2.),area_ratio_min=float(r.min()),
                area_ratio_max=float(r.max()),min_dot=float(cos.min()),nonpositive_normal_dots=int((cos<=0).sum()),
                edge_min=float(e.min()),edge_max=float(e.max()),edge_p01=float(np.quantile(e,.01)),
                edge_p99=float(np.quantile(e,.99)),edge_mean_abs=float(np.mean(abs(e-1.))))
