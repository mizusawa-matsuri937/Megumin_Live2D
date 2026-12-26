"""Local fit margin study for the occipital recess, without changing either source mesh."""
import numpy as np,sys
from pathlib import Path
from run import *
from corridor import gather,cut,gaps
import curve
import verify as neck_verify
from aperture import create
u,jaw_faces,_,fi,_=curve.part('head',[-.008,-.031,.94],[.114,.031,1.020])
facemask=np.load(WORK/'head_hair.npy')[fi] <= .5
v,f,hair=gather()
# Only active contact is around the upper nape, not the rest of the head.
h=Mesh(*compact(v,f[hair]))
back=Mesh(*compact(v,f[hair&(v[f,0]<=.035).all(1)]))
x0,x1,z0,z1=.024,.037,.982,.991
hh=create(v,f,x0,x1,z0,z1)
slices=[(z,hh(z)) for z in np.arange(z0+.0000125,z1,.000025)]
v,f,vid,_,mat=curve.part("body01",curve.LOW,curve.HIGH)
mask=(v[:,2]>.96)[f].any(axis=1)

original=curve.rise

def assess(drop,back_x=0,front_drop=0):
    sm=curve.smooth
    def candidate(y):
        q=original(y)*1000
        x,t,z=q.T
        x+=sm(983,989,z)*(1-sm(30,37,x))*back_x
        z-=sm(982,989,z)*(drop+front_drop*sm(30,38,x))
        return q*.001
    try:p=curve.build2(candidate)
    except AssertionError:print('orientation failed',drop,back_x,front_drop);return
    b=v.copy();b[np.searchsorted(vid,p['ids'])]=p['v']
    neck=Mesh(b,f[mat==22])
    r=h.check(neck);rear=back.check(neck)
    bb=create(b,f,x0,x1,z0,z1)
    total=0;largest=0
    for z,head_xz in slices:
        g=gaps(np.vstack((head_xz,bb(z))),x0,x1)
        if g:
            total+=sum(bt-at for at,bt in g)*.000025
            largest=max(largest,max(bt-at for at,bt in g))
    cap=neck_verify.cap(v,b,u,jaw_faces[facemask])
    print('param',drop,back_x,front_drop,'hair',round(r['distance_BU']*1000,5),'back',round(rear['distance_BU']*1000,5),'bg',round(total*(1536/.109)**2,1),'cap',cap['behind_skin_surface'],round(cap['depth_X_BU'][0]*1000,4),'top',round(1000*b[:,2].max(),5),flush=True)
if __name__=='__main__':
    for drop in [0,.15,.2,.25,.3,.35,.4,.45,.5,.55]:
        assess(drop)
    for args in [(.20,.2,.2),(.25,.25,.2),(.3,.3,.15),(.25,.3,.25),(.22,.4,.26),(.3,.35,.25),(.34,.4,.16),(.25,.45,.35),(.20,.6,.4),(.20,.6,.5)]:
        assess(*args)

