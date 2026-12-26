"""Raise a curved nape into the measured recess between D02 hair and jaw."""
from fit import BASE, WORK, LOW, HIGH, part, normals, column, form, smooth
import numpy as np

def rise(v):
    x,y,z=column(v)
    y*=1-.035*smooth(960.,980.,z)
    x-=smooth(960.,968.,z)*1.0
    x+=smooth(966.,975.,z)*2.65
    def sp(t,a):return a*np.logaddexp(0,t/a)
    x+=2.2*sp(z-974.,.52)
    h=16.51-sp(x-29.1,.3)*.585-.012*y*y-.78*smooth(1.,7.,np.abs(y))
    h=sp(h,1.4)
    z=z+smooth(960.,975.,z)*h
    return np.stack([x,y,z],1)*.001

def build2(surface=None):
    # Recover the existing C26B ring vertex numbers without altering face order.

    v,f,vid,_,mat=part('body01',LOW,HIGH)
    mat4=np.load(WORK/'body01.npz')['matrix']
    world_target=(surface or rise)(v)
    p0=form(v)
    world_target[v[:,2]<=.960]=p0[v[:,2]<=.960]
    # A constrained oriented-area correction protects skinny source triangles.
    g=f[(v[:,2]>.96)[f].any(1)]
    n0=normals(v,g)
    a=(n0**2).sum(1)
    for it in range(35):
        n1=normals(world_target,g)
        scores=(n1*n0).sum(1)/a
        sel=scores<.155
        if not sel.any():break
        i=g[sel];w=world_target[i]
        grads=np.cross(w[:,[1,2,0]]-w[:,[2,0,1]],n0[sel,None,:])/a[sel,None,None]
        corr=grads*((.180-scores[sel])/(grads**2).sum((1,2)))[:,None,None]
        np.add.at(world_target,i,corr)
    assert scores.min()>.15
    co=((world_target-mat4[:3,3])@np.linalg.inv(mat4[:3,:3]).T).astype('f')
    world=(co@mat4[:3,:3].T+mat4[:3,3]).astype('f')
    sel=(v[:,2]>.938)&np.any(world!=v,axis=1)
    assert np.all(mat[sel[f].any(axis=1)]==22)
    return dict(ids=vid[sel],v=world[sel],co=co[sel])
