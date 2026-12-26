"""Compile and call a standalone triangle BVH in the current process."""
import ctypes as C
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import numpy as np

ROOT=Path(__file__).resolve().parent
def _module():
    with TemporaryDirectory(prefix='a02-bvh-',dir=ROOT) as tmp:
        so=Path(tmp)/'tri.dylib'
        subprocess.run(['clang++','-std=c++17','-Wall','-Wextra','-O3','-dynamiclib',str(ROOT/'tri.cpp'),'-o',str(so)],check=True)
        dll=C.CDLL(str(so))
    p=C.c_void_p
    for name,args,res in [
        ('newbvh',[p,C.c_int,p,C.c_int],p),
        ('freebvh',[p],None),
        ('reframe',[p,p,p],None),
        ('checkbvh',[p,p,C.c_int,p,C.c_int,p],None),
        ('projectedgap',[p,p,p,p],None)
    ]:
        f=getattr(dll,name)
        f.restype=res
        f.argtypes=args
    return dll
_D=_module()

class Mesh:
    def __init__(self,v,f):
        v=np.ascontiguousarray(v,dtype='f8')
        f=np.ascontiguousarray(f,dtype='i4')
        assert v.ndim==2 and v.shape[1]==3 and np.isfinite(v).all()
        assert f.ndim==2 and f.shape[1]==3 and f.min()>=0 and f.max()<len(v)
        self.n=len(f)
        self.ptr=_D.newbvh(v.ctypes.data,len(v),f.ctypes.data,len(f))
        self.v=v
    def __del__(self):
        if getattr(self,'ptr',None):_D.freebvh(self.ptr)
    def pose(self,m):
        m=np.ascontiguousarray(m,dtype='f8')
        assert m.shape in ((3,4),(4,4)) and np.isfinite(m).all()
        _D.reframe(self.ptr,self.v.ctypes.data,m.ctypes.data)
    def check(self,b,*,ignore_shared=False,overlap_only=False,contact_cap=0):
        out=np.empty(18,'f8')
        samp=np.empty((contact_cap,6),'f8')
        flags=int(ignore_shared)+2*int(overlap_only)+4*int(self is b)
        _D.checkbvh(self.ptr,b.ptr,flags,out.ctypes.data,contact_cap,samp.ctypes.data)
        r=dict(contacts=int(out[0]),cross=int(out[1]),triangle_pairs_tested=int(out[2]))
        if out[4]>=0 and not overlap_only:
            r.update(distance_BU=float(out[3]),face_ids=out[4:6].astype(int).tolist(),point_a=out[6:9].tolist(),point_b=out[9:12].tolist())
        if r['contacts']:
            r.update(sample_min=out[12:15].tolist(),sample_max=out[15:18].tolist())
        if contact_cap:return r,samp[:r['contacts']]
        return r
    def xgap(self,b,per_face=False):
        """Gap along +X from b to self. A negative value means a forward obstruction."""
        out=np.empty(5,'f8')
        gaps=np.full(b.n,np.inf) if per_face else None
        _D.projectedgap(self.ptr,b.ptr,out.ctypes.data,gaps.ctypes.data if per_face else None)
        r={} if out[4]==0 else dict(x_gap_BU=float(out[0]),front_surface=out[1:4].tolist())
        return (r,gaps) if per_face else r

def rot(axis,deg,pivot=(0,0,0)):
    """Right-handed rotation in degrees about X (roll), Y (pitch), Z (yaw)."""
    axis='xyz'.index(axis)
    p,q=(axis+1)%3,(axis+2)%3
    t=np.deg2rad(deg)
    m=np.eye(4)
    m[p,p]=m[q,q]=np.cos(t)
    m[q,p]=np.sin(t);m[p,q]=-np.sin(t)
    m[:3,3]=np.asarray(pivot)-m[:3,:3]@pivot
    return m
