"""Small orthographic z-buffer renderer of whitelisted local mesh data.

Only produces engineering diagrams, no Blender assets, no external resources.
Triangles interpolate depth and scalar fields barycentrically. Quads render
as two triangles with their diagonals suppressed in the wire view.
"""
import numpy as np
from PIL import Image
import plates
from draw_rig import projection

def rgb(s):
    return np.array(list(bytes.fromhex(s.removeprefix('#'))),float)

def lut(colors,n=2048):
    a=np.array([rgb(c) for c in colors])
    return np.stack([np.interp(np.linspace(0,1,n),np.linspace(0,1,len(a)),v) for v in a.T],axis=1)

def render(bounds,v,f,yaw=0,pitch=0,center=None,scale=None,wire=1.,fill='#adcac9',edges='#314f5d',
           scalar=None,levels=None,scalar_range=(0.,1.),shade=True,dpi=2):
    """Rasterize original faces and return camera parameters in source units."""
    x0,y0,w,h=map(int,bounds)
    P=projection(yaw,pitch)
    v=np.asarray(v,float); f=np.asarray(f,'i')
    m=v@P.T
    if center is None:
        o=(m.max(0)+m.min(0))*.5
    else:o=P@np.array(center,float)
    if scale is None:scale=.965*min(w/np.ptp(m[:,0]),h/np.ptp(m[:,1]))
    m[:,:2]=(m[:,:2]-o[:2])*[scale*dpi,-scale*dpi]+[w*dpi/2,h*dpi/2]
    n=len(f)
    if f.shape[1]==4:
        f=np.concatenate((f[:,[0,1,2]],f[:,[0,2,3]]))
        show=np.tile(np.array([[1,0,1],[1,1,0]],dtype=bool).repeat(n,axis=0),(1,1))
    else:show=np.ones_like(f,dtype=bool)
    m=m.astype(np.float32)
    a,b,c=m[f].transpose(1,0,2)
    u0,v0,w0=v[f].transpose(1,0,2)
    norm=np.cross(v0-u0,w0-u0)
    norm/=np.maximum(np.linalg.norm(norm,axis=1,keepdims=True),1.e-18)
    light=np.abs((norm@P.T)@np.array([-.39,.51,.766]))
    lum=.80+.20*light if shade else np.ones(len(f))
    box=m[f][:,:,:2]
    lo=np.maximum(0,np.ceil(box.min(1)-.5)).astype('i')
    hi=np.minimum([w*dpi,h*dpi],np.floor(box.max(1)+.5)).astype('i')
    wh=np.maximum(0,hi-lo)
    u=b-a; t=c-a
    det=u[:,0]*t[:,1]-u[:,1]*t[:,0]
    keep=(wh[:,0]*wh[:,1]>0)&(np.abs(det)>1e-6)
    order=np.flatnonzero(keep)
    heights=np.abs(det[:,None])/np.maximum(np.linalg.norm(np.stack([b[:,:2]-c[:,:2],a[:,:2]-c[:,:2],a[:,:2]-b[:,:2]],axis=1),axis=2),1e-7)
    z=np.full((h*dpi*w*dpi,),-np.inf,'f')
    own=np.full(z.shape,-1,'i')
    flat=np.empty((len(z),3),'B')
    flat[:]=rgb(plates.paper)
    if isinstance(fill,str):
        fc=np.broadcast_to(rgb(fill),(len(f),3))
    else:fc=np.tile(fill,(len(f)//n,1))
    if scalar is not None:
        ramp=lut(levels)
        values=np.asarray(scalar,'f')[f]
    cost=np.cumsum((wh[order,0]*wh[order,1]).astype(np.int64))
    start=0
    while start<len(order):
        stop=max(start+1,np.searchsorted(cost,(cost[start-1] if start else 0)+300000))
        ids=order[start:stop]
        start=stop
        npx=wh[ids,0]*wh[ids,1]
        which=np.repeat(ids,npx)
        local=np.arange(len(which),dtype='i')-np.repeat(np.cumsum(npx,dtype='i')-npx,npx)
        x=lo[which,0]+local%wh[which,0]
        y=lo[which,1]+local//wh[which,0]
        x1=x.astype('f')+.5-a[which,0]
        y1=y.astype('f')+.5-a[which,1]
        l=(x1*t[which,1]-y1*t[which,0])/det[which]
        r=(u[which,0]*y1-u[which,1]*x1)/det[which]
        ok=(l>=-1e-5)&(r>=-1e-5)&(l+r<=1.00001)
        which,l,r,idx=which[ok],l[ok],r[ok],(y*w*dpi+x)[ok]
        depth=a[which,2]+u[which,2]*l+t[which,2]*r
        np.maximum.at(z,idx,depth)
        ok=depth>=z[idx]
        which,l,r,idx=which[ok],l[ok],r[ok],idx[ok]
        own[idx]=which
        bary=np.stack([1-l-r,l,r],axis=1)
        if scalar is None: color=fc[which]
        else:
            vals=np.sum(values[which]*bary,axis=1)
            vals=np.clip((vals-scalar_range[0])/(scalar_range[1]-scalar_range[0]),0,1)
            color=ramp[(vals*(len(ramp)-1)).astype('i')]
        color=color*lum[which,None]
        if wire:
            edist=np.min(np.where(show[which],heights[which]*bary,np.inf),axis=1)
            weight=np.clip(.5+.5*wire*dpi-edist,0,1)
            color+=weight[:,None]*(rgb(edges)-color)
        flat[idx]=np.clip(color,0,255).astype('B')
    img=Image.fromarray(flat.reshape(h*dpi,w*dpi,3))
    if dpi!=2:img=img.resize((w*2,h*2),Image.Resampling.LANCZOS)
    plates.im.paste(img,(2*x0,2*y0))
    return dict(yaw=yaw,pitch=pitch,px_per_BU=scale,projection_center=o.tolist(),bounds=list(bounds),visible_pixels=int(np.sum(own>=0)))
