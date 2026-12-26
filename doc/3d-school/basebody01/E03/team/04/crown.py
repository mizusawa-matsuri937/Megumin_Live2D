"""Optional E03 local shoulder corrective. One independent key per side, no drivers."""
import numpy as np


def _ease(x):
    u=np.clip(x,0.,1.)
    return u*u*(3.-2.*u)


def delta(points,side):
    """Return original-space displacements of N01 shoulder vertices, in BU."""
    p=np.asarray(points)
    s=(1 if side=='L' else -1)
    x,y,z=p.T
    u=s*y
    mask=(u>.084)&(u<.142)&(z>.814)&(z<.906)&(x>.003)&(x<.061)
    ids=np.flatnonzero(mask)
    a,b,c=(p[ids].astype(float)*1000).T
    b=b*s
    phi=_ease((b-84.)/22.)*_ease((142.-b)/22.)*_ease((c-814.)/25.)*_ease((906.-c)/21.)
    phi*=_ease((29.-np.abs(a-32.))/18.)
    amp=.0065*np.exp(-((c-863.)/30.)**2-((b-113.)/31.)**2)*phi
    # The underlying deltoid lies 8–10e-3 BU inward of the sleeve crown.
    # Add a bounded shoulder-centred residual before the rotation.
    r=np.hypot(a-32.,.9135*(b-82.)+.4065*(c-877.))
    amp+=.00355*np.exp(-((c-852.)/20.)**2-((b-114.)/22.)**2)*phi*_ease((28.-r)/8.)
    return ids,amp[:,None]*np.array([0.,s*.84,.5425864])


def axis_gain(v,side):
    """The weight is exact zero outside the lateral arc, one close to horizontal."""
    y=(1 if side=='L' else -1)*v[1]
    return float(_ease((y-.42)/.56)*_ease((.92-abs(v[2]))/.54))


def quaternion_gain(q,side):
    """q from E03's FK pose record, entries in scalar-first order."""
    side_id='.'+side
    v=np.array([-.006,.065 if side=='L' else -.065,-.146])
    v/=np.linalg.norm(v)
    for prefix in ('upper_arm','clavicle'):
        a=np.asarray(q.get(prefix+side_id,(1.,0.,0.,0.)))
        d=2*np.cross(a[1:],v)
        v=v+a[0]*d+np.cross(a[1:],d)
    return axis_gain(v,side)


def install(obj):
    """Add sparse shape deltas to the body or evaluated rest shirt, never to the source."""
    if not obj.data.shape_keys:
        obj.shape_key_add(name='Basis',from_mix=False)
    original=obj.data.shape_keys.key_blocks['Basis']
    coords=np.empty(3*len(original.data),np.float32)
    original.data.foreach_get('co',coords)
    xyz=coords.reshape(-1,3)
    out={}
    for side in 'LR':
        ids,d=delta(xyz,side)
        name='E03 · Shoulder.'+side
        k=obj.data.shape_keys.key_blocks.get(name)
        if k is None:k=obj.shape_key_add(name=name,from_mix=False)
        k.relative_key=original
        for idx,v in zip(ids,(xyz[ids]+d).tolist()):
            k.data[int(idx)].co=v
        k.value=0.
        out[side]=k
    obj.data.update()
    return out
