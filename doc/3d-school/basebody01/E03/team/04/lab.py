"""Lightweight shoulder tests on N01 local patches, FK and dual quaternion skinning."""
from pathlib import Path
import json
import os
import sys
import tempfile
import numpy as np
from scipy.spatial.transform import Rotation as R
from functools import lru_cache
import shoulder

HERE=Path(__file__).resolve().parent
E03=HERE.parents[1]
BASE=E03.parent
JOINTS=json.loads((BASE/'E02-neck/records/joints.json').read_text())['joints']
def point(name):
    return np.array(JOINTS[name]['xyz'])


@lru_cache(None)
def mesh_class():
    # Reuse the exact project triangle tester, compiling only in this work folder.
    sys.path.insert(0,str(BASE/'E01/src'))
    import hair_check as hc
    tempfile.tempdir=str(HERE)
    os.environ['CLANG_MODULE_CACHE_PATH']=str(HERE/'clang')
    return hc._geom().Mesh


def qmul(q,b):
    v,w=q[...,:3],q[...,3:]
    v1,w1=b[...,:3],b[...,3:]
    return np.concatenate((w*v1 + w1*v + np.cross(v,v1),w*w1-(v*v1).sum(-1,keepdims=True)),axis=-1)


def dq(q,t,w):
    q=np.asarray(q)
    t=np.asarray(t)
    qd=.5*qmul(np.column_stack([t,np.zeros(len(t))]),q)
    a,b=w@q,w@qd
    n=np.linalg.norm(a,axis=1,keepdims=True)
    # Convert a unit dual quaternion to a rigid transform.
    a/=n
    b/=n
    offset=2*qmul(b,a*[-1,-1,-1,1])[:,:3]
    return R.from_quat(a),offset


def rotation_between(a,b):
    axis=np.cross(a,b)
    n=np.linalg.norm(axis)
    return R.from_rotvec(axis*np.arctan2(n,a@b)/n) if n>1e-12 else R.identity()


def pose(side,plane,angle,participation=.205):
    sign=1. if side=='L' else -1.
    clav=point('clavicle.'+side)
    scap=point('scapula.'+side)
    pivot=point('shoulder.'+side)
    arm=point('elbow.'+side)-pivot
    initial=np.degrees(np.arctan2(arm[1]*sign,-arm[2]))
    delta=(angle-initial) if plane=='side' else angle
    progress=np.clip(angle/80,0,1)
    elevation=delta*participation if plane=='side' else .135*angle
    reach=0 if plane=='side' else 10*progress
    C=R.from_euler('xz',[sign*elevation,-sign*reach],degrees=True)
    h=C.apply(pivot-clav)+clav
    T=C*R.from_euler('x',sign*.24*elevation,degrees=True)
    if plane=='side':
        A=R.from_euler('x',sign*delta,degrees=True)
    else:
        r=np.deg2rad(angle)
        spread=np.deg2rad((1-progress)*initial+progress*10)
        goal=[np.sin(r)*np.cos(spread),sign*np.sin(spread),-np.cos(r)*np.cos(spread)]
        A=rotation_between(C.apply(arm),goal)*C
    rotations=[R.identity(),C,T,A]
    translations=[np.zeros(3),clav-C.apply(clav),C.apply(scap-clav)+clav-T.apply(scap),h-A.apply(pivot)]
    return R.concatenate(rotations).as_quat(),np.array(translations)


def deform(p,w,transforms):
    r,t=dq(*transforms,w)
    return r.apply(p)+t


def crop(d,side,low=.752):
    v=d['v']; f=d['f']
    mask=(v[:,1]*(1. if side=='L' else -1.)>.012)&(v[:,2]>low)&(v[:,2]<.935)
    sel=mask[f].all(axis=1)
    ids,ix=np.unique(f[sel],return_inverse=True)
    return dict(v=v[ids].astype(float),f=ix.reshape(-1,3).astype('i'),ids=d['ids'][ids],faces=d['faces'][sel])


def surface(side):
    d=np.load(E03/'work/shoulder.npz')
    shirt=np.load(E03/'work/shirt_eval.npz')
    return crop(d,side), crop(shirt,side)


def length(x):
    return np.linalg.norm(x,axis=-1)


def normal(p,f):
    a,b,c=p[f].transpose(1,0,2)
    return np.cross(b-a,c-a)


def measurement(surface,w,transforms):
    v,f=surface['v'],surface['f']
    def_v=deform(v,w,transforms)
    # Index by each face's barycentric weight, map the parent rest normal to the local rotated frame.
    r,t=dq(*transforms,w[f].mean(1))
    n=r.apply(normal(v,f))
    m=normal(def_v,f)
    dots=(m*n).sum(1)/np.maximum(length(m)*length(n),1.e-24)
    a,b=f[:,[0,1,2]].ravel(),f[:,[1,2,0]].ravel()
    e=length(def_v[b]-def_v[a])/length(v[b]-v[a])
    A=length(m)/length(n)
    Mesh=mesh_class()
    obj=Mesh(def_v,f)
    hit,samps=obj.check(obj,ignore_shared=True,overlap_only=True,contact_cap=4)
    return obj,dict(self_contacts=hit['contacts'],self_sample_ids=surface['faces'][samps[:,:2].astype(int)].tolist(),min_dot=dots.min(),opposed=int((dots<=0).sum()),min_dot_tri=int(surface['faces'][dots.argmin()]),min_dot_xyz=v[f[dots.argmin()]].mean(0).tolist(),area_ratio=length(m).sum()/length(n).sum(),face_ratio=np.quantile(A,[0,.01,.99,1]).tolist(),edge_ratio=np.quantile(e,[0,.01,.99,1]).tolist(),max_weight_jump=np.abs(w[a]-w[b]).max())


def run(side,fn,plane,angle,participation=.205):
    skin,shirt=surface(side)
    tr=pose(side,plane,angle,participation)
    objA,ma=measurement(skin,np.stack(list(fn(skin['v'],side).values()),1),tr)
    objB,mb=measurement(shirt,np.stack(list(fn(shirt['v'],side).values()),1),tr)
    contact=objA.check(objB)
    return dict(side=side,candidate=fn.__name__,plane=plane,angle=angle,skin=ma,shirt=mb,contact=contact)

if __name__=='__main__':
    for side in 'L':
        for fn in shoulder.basic,shoulder.weights:
            for plane in 'side','front':
                for angle in [45,90,120,155]:
                    d=run(side,fn,plane,angle)
                    print(fn.__name__,plane,angle,*[(k,d[k]['self_contacts'],d[k]['opposed'],round(d[k]['min_dot'],2),np.round(d[k]['edge_ratio'],2)) for k in ('skin','shirt')],d['contact']['contacts'],flush=True)
