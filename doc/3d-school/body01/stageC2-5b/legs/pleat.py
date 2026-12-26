"""Curved underfold inside the existing central overlap. Output in Blender world units."""
from pathlib import Path
from scipy.interpolate import PchipInterpolator
import numpy as np
D=Path(__file__).resolve().parent
# x points at the viewer. z and the x and y bounds are in .001 BU.
guide=np.array([
 [539,63.1, -2.10, 85.7, 15.7],
 [549,63.4, -1.80, 85.4, 15.5],
 [558,65.6, -1.20, 85.0, 15.1],
 [562,66.9,  -.62, 84.8, 14.9],
 [565,68.25, -.24, 84.6, 14.5],
 [568,69.95,  .21, 84.4, 14.3],
 [570,71.23,  .66, 84.3, 14.1],
 [572,72.68, 1.44, 84.2, 13.9],
 [574,74.15, 2.83, 84.2, 13.7],
 [576,75.47, 3.32, 84.1, 13.8],
 [580,77.28, 4.72, 84.1, 14.4],
 [585,79.24, 8.70, 84.6, 16.8],
 [590,81.67,14.02, 85.6, 19.8],
 [594,83.29,18.02, 86.7, 22.7]])
bounds=PchipInterpolator(guide[:,0],guide[:,1:])
def grid():
    # Closed rounded box in pattern coordinates. Each chart has its own UV island.
    N=np.array([8,100,220])
    dims=np.array([1.34,17.,54.])
    idx=np.indices(N+1,dtype='i')
    surf=np.any((idx==0)|(idx==N[:,None,None,None]),axis=0)
    vi=np.full(surf.shape,-1,'i')
    vi[surf]=np.arange(surf.sum());q=idx[:,surf].T/N*dims
    radius=.49
    close=np.maximum(radius,np.minimum(q,dims-radius))
    delta=q-close
    q=close+delta*(radius/np.maximum(1e-9,np.linalg.norm(delta,axis=1)))[:,None]
    # A face-boundary vertex is always outside the inset box.
    pos=q/dims
    index=[];uv=[];surf_id=[]
    # Derivatives of a,b must follow the outward normal.
    islands=[((.04,.04),(.38,.92)),((.46,.04),(.38,.92)),
             ((.863,.04),(.032,.92)),((.91,.04),(.032,.92)),
             ((.964,.04),(.023,.27)),((.964,.40),(.023,.27))]
    for side in range(6):
        axis=side//2;sg=side%2
        a,b=(axis+1)%3,(axis+2)%3
        sub=np.take(vi,-1 if sg else 0,axis=axis)
        if axis==1:sub=sub.T
        aa,ab,bb,ba=(s.ravel() for s in [sub[:-1,:-1],sub[1:,:-1],sub[1:,1:],sub[:-1,1:]])
        face=np.concatenate((np.stack((aa,ab,bb),1),np.stack((aa,bb,ba),1)))
        if not sg:face=face[:,::-1]
        ux=pos[:,a] if sg else 1-pos[:,a]
        tc=np.stack((ux,pos[:,b]),1)
        if axis==1:tc=np.stack((1-tc[:,1],tc[:,0]),1)
        offset,scale=islands[side]
        uv.append(tc[face]*scale+offset)
        index.append(face);surf_id.append(np.full(len(face),side))
    return pos,np.vstack(index).astype('i'),np.vstack(uv).astype('f'),np.concatenate(surf_id)
def shape(pos):
    w,u,v=pos.T
    low=540.67-2.81*u+.10*np.sin(np.pi*u)
    band=558.60-3.20*u+.20*np.sin(np.pi*u)
    ratio=74/220
    z=np.where(v<=ratio,low+v/ratio*(band-low),band+(v-ratio)/(1-ratio)*(593.3-band))
    x0,y0,x1,y1=bounds(z).T
    # S curve behind the inner lip, then into the back of the outer pleat.
    y=y0+(y1-y0)*u
    bend=.275+.055*np.clip((553-z)/12,0,1)
    t=np.clip((u-bend)/(.967-bend),0,1)
    f=t*t*(3.-2*t)
    taper=1-.56*np.clip((z-572)/9,0,1)
    x=x0+(x1-x0)*(.968*f+.032*u)+(w-.5)*1.34*taper
    return np.stack((x,y,z),1)*.001
def build():
    coords,f,uv,side=grid()
    verts=shape(coords).astype('<f4');tri=verts[f].astype(float)
    # The bottom band lines up with the existing sloped brown hem.
    u=coords[f,1].mean(axis=1)
    border=.5586-.0032*u+.0002*np.sin(np.pi*u)
    zone=np.where(tri[:,:,2].mean(1)<border,1,2).astype('u1')
    vec=np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0]);vsum=np.einsum('ij,ij',vec,tri[:,0])/6
    du=uv[:,1]-uv[:,0];dv=uv[:,2]-uv[:,0]
    assert vsum>0 and np.all(np.linalg.norm(vec,axis=1)>0)
    assert np.all(du[:,0]*dv[:,1]-du[:,1]*dv[:,0]>0)
    print('mesh',len(verts),len(f),'volume',vsum,'zones',np.bincount(zone),'min area',.5*np.min(np.linalg.norm(vec,axis=1)))
    return dict(verts=verts,faces=f,uv=uv,zone=zone)
