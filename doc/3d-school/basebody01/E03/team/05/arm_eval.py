"""Offline E03-05 DQ / LBS reference for N01 arm crops. No .blend access."""
import sys, json, os, time
from pathlib import Path
import ctypes as C, tempfile, subprocess
import numpy as np
import arm

ROOT = Path(__file__).resolve().parent
E03 = ROOT.parents[1]
BASE = E03.parent
WORK = E03/'work'
J = json.loads((BASE/'E02-neck/records/joints.json').read_text())['joints']
for side in 'LR':
    for key, xyz in zip(('shoulder','elbow','wrist','palm'), arm.LANDMARKS[side]):
        assert np.allclose(J[key+'.'+side]['xyz'], xyz, atol=2e-15, rtol=0)

def qmul(a,b):
    a,b = np.asarray(a), np.asarray(b)
    x,y = a[...,1:],b[...,1:]
    return np.concatenate(((a[...,0]*b[...,0]-(x*y).sum(-1))[...,None],
                           a[...,:1]*y+b[...,:1]*x+np.cross(x,y)),axis=-1)

def quat(ax,ang):
    a = np.deg2rad(ang)/2.
    return np.r_[np.cos(a),np.sin(a)*np.asarray(ax)]

def rotate(q,v):
    q = np.asarray(q)
    u = q[...,1:]
    return v + 2*np.cross(u,np.cross(u,v)+q[...,:1]*v)

def xforms(side, bend_deg=0., twist_deg=0., flex_deg=0., dev_deg=0.):
    e,w,h,_,_,t,_ = arm.frame(side)
    x,_,z = np.asarray(J['wrist.'+side]['axes_xyz'])
    q0 = quat(h,0)
    q1 = quat(h,bend_deg)
    q2 = qmul(q1,quat(t,twist_deg))
    q3 = qmul(q2,qmul(quat(x,flex_deg),quat(z,dev_deg)))
    q = np.array([q0,q1,q2,q3])
    assert np.all(q@q.T > 0), "Repeat with explicit shortest-arc alignment beyond 180°"
    tr = e - rotate(q,e)
    tr[-1] = tr[-2]+rotate(q2,w)-rotate(q3,w)
    qd = 0.5*qmul(np.c_[np.zeros(4),tr],q)
    return q,qd,tr

def deform(p,side,angles,*,candidate='D',method='DQ',weights=None):
    q,qd,tr = xforms(side,*angles)
    w = np.asarray(arm.components(p,side,candidate)).T if weights is None else weights
    a = w@q
    norm = np.linalg.norm(a,axis=1,keepdims=True)
    a /= norm
    if method == 'DQ':
        d = w@qd/norm
        trans = 2.*qmul(d,a*np.array([1.,-1.,-1.,-1.]))[:,1:]
        v = rotate(a,p)+trans
    elif method == 'LBS':
        v = np.sum([w[:,i,None]*(rotate(q[i],p)+tr[i]) for i in range(4)],axis=0)
    else:
        raise ValueError(method)
    return v,a

def rigid(p,side,angles,i):
    q,_,tr=xforms(side,*angles)
    return rotate(q[i],p)+tr[i]

def load(name):
    with np.load(WORK/(name+'.npz')) as d:
        v,f = d['v'],d['f']
        ids = d['ids'] if 'ids' in d else np.arange(len(v))
        faces = d['faces'] if 'faces' in d else np.arange(len(f))
        assert f.ndim==2 and f.shape[1]==3 and f.min()>=0 and f.max()<len(v)
        if name=='arms':
            sel = np.isin(d['E02 Region'],[11,12,13,14,19,21,22,23,24,29])
            f=f[sel]; faces=faces[sel]
        return v,f,ids,faces

def crop(mesh, mask):
    v,f,ids,faces=mesh
    ok=mask[f].all(1)
    vids,inv=np.unique(f[ok],return_inverse=True)
    return v[vids].astype(float),inv.reshape(-1,3).astype(np.int32),ids[vids],faces[ok]

def section(mesh,side,selector):
    v,f,ids,faces=mesh
    m = v[:,1]*(1. if side=='L' else -1.)>.07
    m[m] = selector(*arm.project(v[m],side))
    return crop(mesh,m)

# Read-only use of the project's native narrow phase. All compiler output is local.
def kernel():
    src=BASE.parent/'assembly02/research/collision/tri.cpp'
    with tempfile.TemporaryDirectory(dir=ROOT,prefix='bvhtmp-') as tmp:
        out=Path(tmp)/'tri.dylib'
        env=dict(os.environ,TMPDIR=tmp,TMP=tmp,TEMP=tmp,CLANG_MODULE_CACHE_PATH=tmp+'/clang')
        subprocess.run(['clang++','-O3','-std=c++17','-dynamiclib',str(src),'-o',str(out)],check=True,env=env)
        lib=C.CDLL(str(out))
    p,i=C.c_void_p,C.c_int
    for name,args,res in [('newbvh',[p,i,p,i],p),('freebvh',[p],None),
                          ('checkbvh',[p,p,i,p,i,p],None)]:
        fn=getattr(lib,name); fn.argtypes=args; fn.restype=res
    return lib

class Surface:
    lib=None
    def __init__(self,v,f,ids,fids):
        if Surface.lib is None: Surface.lib=kernel()
        v,f = np.ascontiguousarray(v,'f8'), np.ascontiguousarray(f,'i4')
        assert np.isfinite(v).all() and f.min()>=0 and f.max()<len(v)
        self.ptr=self.lib.newbvh(v.ctypes.data,len(v),f.ctypes.data,len(f))
        self.fids=fids
        self.ids=ids[f]
    def __del__(self):
        if getattr(self,'ptr',None): self.lib.freebvh(self.ptr)
    def check(self, other=None, cap=2):
        same=other is None
        if same: other=self
        o=np.empty(18,dtype='f8')
        pairs=np.empty((cap,6),dtype='f8')
        self.lib.checkbvh(self.ptr,other.ptr,7 if same else 0,o.ctypes.data,cap,pairs.ctypes.data)
        def id_pair(a,b):
            a,b=int(a),int(b)
            return dict(faces=[int(self.fids[a]),int(other.fids[b])],
                        vertices=[self.ids[a].tolist(),other.ids[b].tolist()])
        out=dict(contacts=int(o[0]),cross=int(o[1]),pairs_tested=int(o[2]))
        if not same and o[4]>=0:
            out.update(distance_BU=float(o[3]),nearest=id_pair(o[4],o[5]))
        if o[0]>0:
            out['samples']=[id_pair(a,b) for a,b,*_ in pairs[:int(o[0])]]
        return out

def edge_map(f,n):
    e=np.concatenate((f[:,[0,1]],f[:,[1,2]],f[:,[2,0]]))
    lo=e.min(1).astype('i8')
    key=lo*n+e.max(1)
    idx=np.argsort(key)
    aligned=key[idx]
    shared=aligned[:-1]==aligned[1:]
    assert not (shared[:-1]&shared[1:]).any()
    parallel=np.stack((idx[:-1][shared],idx[1:][shared]),axis=1)
    bound=e[idx[~(np.r_[shared,False]|np.r_[False,shared])]]
    return bound,parallel%len(f)

def capped_volume(v,f,groups):
    p=v-v.mean(0)
    def vol6(x,y,z):
        return np.einsum('ij,ij->',x,np.cross(y,z))
    vol=vol6(*p[f.T])
    for a,b in groups:
        vol+=vol6(p[b],p[a],p[a].mean(0))
    return vol/6.

def unit_rows(v):
    return v/np.maximum(np.linalg.norm(v,axis=1,keepdims=True),1e-50)

def dot(a,b):
    return np.einsum('ij,ij->i',a,b)

def tri_frame(p,f):
    a,b,c=p[f.T]
    u,v=b-a,c-a
    cross=np.cross(u,v)
    return u,v,np.linalg.norm(cross,axis=1),unit_rows(cross)

class Probe:
    def __init__(self,mesh,side,axis=0):
        self.mesh=mesh
        self.side=side
        p,f,ids,fids=mesh
        self.t=arm.project(p,side)[axis]
        bound,self.shared=edge_map(f,len(p))
        self.caps=[bound[m].T for m in (self.t[bound].mean(1)<0,self.t[bound].mean(1)>=0)]
        assert all(len(a)>0 and np.array_equal(np.sort(a),np.sort(b)) for a,b in self.caps)
        self.V0=capped_volume(p,f,self.caps)
        assert self.V0>0
        u,v,self.area,self.n=tri_frame(p,f)
        self.E,self.F,self.G=dot(u,u),dot(u,v),dot(v,v)
    def measure(self,v,q,check=True):
        p,f,ids,fids=self.mesh
        u,w,area,normal=tri_frame(v,f)
        ref=rotate(unit_rows(q[f].sum(1)),self.n)
        cos=dot(ref,normal)
        h,i,j=dot(u,u),dot(u,w),dot(w,w)
        tr=(h*self.G - 2*i*self.F + j*self.E)/self.area**2
        ratio=area/self.area
        high=np.sqrt((tr+np.sqrt(np.maximum(0,tr**2-4*ratio**2)))*.5)
        low=ratio/np.maximum(high,1.e-30)
        a,b=self.shared.T
        angles=np.rad2deg(np.arccos(dot(normal[a],normal[b]).clip(-1.,1.)))
        metrics=dict(
            volume_ratio=float(capped_volume(v,f,self.caps)/self.V0),
            min_area_ratio=float(ratio.min()),
            min_singular=float(low.min()),p01_singular=float(np.percentile(low,1.)),
            p99_singular=float(np.percentile(high,99.)),max_singular=float(high.max()),
            dihedral_max=float(angles.max()),dihedral_p99=float(np.percentile(angles,99.)),
            normal_vs_rigid_min_cos=float(cos.min()),opposed_local_normal=int((cos<0).sum()),
            degenerate=int((area<=0.).sum()),worst_face=int(fids[low.argmin()]),
            worst_vids=ids[f[low.argmin()]].tolist())
        if check: metrics.update(Surface(v,f,ids,fids).check())
        return metrics
