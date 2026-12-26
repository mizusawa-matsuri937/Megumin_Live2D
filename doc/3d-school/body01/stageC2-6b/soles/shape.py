"""C26B sole contact. Same indices, XY, material regions and UVs as C26."""
import os, numpy as np
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TMP = Path(os.environ["C26B_TMP"])
def read(key): return np.load(TMP / (key+".npy"),mmap_mode="r")
def blend(x,a,b):
    u=np.clip((x-a)/(b-a),0,1)
    return u**3*(10+u*(-15+6*u))
def norm(x): return np.linalg.norm(x,axis=-1)
def unit(x): return x / np.maximum(norm(x)[...,None],1.e-15)

def inside(p, boundary):
    """Soft support-plane distances from actual contour, in .001 BU."""
    t=np.arange(256)*(np.pi/128)
    v=np.array([np.cos(t),np.sin(t)])
    # Measure the two footprints independently, retaining toe-out and stance.
    b=np.max(boundary @ v,axis=0)
    w=[]
    for a in range(0,len(p),2048):
        ds=b-(p[a:a+2048] @ v)
        kernel=np.exp(-(ds-ds.min(axis=1,keepdims=True))/0.69)
        w.append((kernel*ds).sum(axis=1)/kernel.sum(axis=1))
    return np.concatenate(w)

def contact(xyz):
    x,y,z=xyz.T
    h=z.copy()
    for sign in (1,-1):
        for ball in (False,True):
            foot=(y*sign>0)&((x>43.0) if ball else (x<37.5))
            edge=foot&(abs(z-5.40)<.46)
            if ball:
                # Include the actual high arch in support distances so the
                # back of the forefoot has no artificial transverse ridge.
                edge &= (x>48.)
                edge |= (sign*y>0)&(np.abs(x-42)<.46)&(z<7.75)
            a=foot&(z<7.2)
            d=inside(xyz[a,:2],xyz[edge,:2])
            # Round the outer shoulder down into one broad contact face.
            # Shorter heel roll at the rounded back brings the rear contact
            # patch behind the ankle while preserving the open arch.
            roll=11.75 if ball else 6.50+3.75*blend(x[a],-4.,18.)
            t=np.maximum(0.0,1.0-d/roll)
            shoulder=1.85*t*t*(1.0+.67*(1.0-t))
            # Positive residual slope keeps the flank intact, including
            # nearly vertical triangles on both sides of the heel corner.
            u=z[a]
            fillet=.19*u+.81*.39*np.logaddexp(0,(u-2.30)/.39)
            sole=shoulder + fillet*(1-blend(d,.45,3.7))
            wt=1-blend(u,3.6,7.2)
            if ball: wt*=blend(x[a],44,69)
            h[a]=np.where(wt==1,sole,u+wt*(sole-u))
    return h

def proposal():
    co=read("co")
    offset=read("offset")
    i=np.flatnonzero((co[:,2]+offset[2])<.010)
    p=(co[i].astype(np.float64)+offset)*1000.
    q=co[i].copy()
    q[:,2]=(contact(p)*.001-offset[2]).astype(np.float32)
    changed=q[:,2]!=co[i,2]
    return i[changed].astype(np.int32),q[changed]

def local(i,q,halo=.012):
    co=read("co")
    offset=read("offset")
    sel=np.flatnonzero((co[:,2]+offset[2])<halo)
    lookup=np.full(len(co),-1,np.int32)
    lookup[sel]=np.arange(len(sel))
    f=lookup[read("faces")]
    loc=np.flatnonzero(f.min(axis=1)>=0)
    p=(co[sel].astype(np.float64)+offset)*1000
    out=p.copy()
    out[lookup[i]]=(q.astype(np.float64)+offset)*1000
    return p,out,sel,f[loc],loc

def compare(i,q):
    before,after,sel,f,loc=local(i,q)
    active=(before[:,2]!=after[:,2])[f].any(axis=1)
    t0=before[f[active]];t=after[f[active]]
    n0=np.cross(t0[:,1]-t0[:,0],t0[:,2]-t0[:,0])
    n=np.cross(t[:,1]-t[:,0],t[:,2]-t[:,0])
    angle=np.rad2deg(np.arccos(np.clip((unit(n0)*unit(n)).sum(axis=1),-1,1)))
    ratio=norm(n)/norm(n0)
    return dict(before=before,after=after,sel=sel,f=f,loc=loc,active=active,
                t0=t0,t=t,angle=angle,ratio=ratio)

def normal_layer(c):
    """Compute angle-weighted normals across coincident UV seam copies.
    The stored weight tapers into the original shading outside the roll."""
    before,after,sel,f=(c[k] for k in ('before','after','sel','f'))
    pos,i,inv=np.unique(before,axis=0,return_index=True,return_inverse=True)
    inv=inv.reshape(-1)
    xyz=after[i]
    assert np.array_equal(xyz[inv],after)
    tri=inv[f]
    p=xyz[tri]
    a=np.roll(p,-1,axis=1)-p
    b=np.roll(p,1,axis=1)-p
    cp=np.cross(a,b)
    wa=np.arctan2(norm(cp),np.sum(a*b,axis=2))
    n=np.zeros_like(xyz)
    np.add.at(n,tri,unit(cp)*wa[:,:,None])
    n=unit(n)
    # Two small bilateral passes suppress averaging across large creases.
    edge=np.concatenate((tri[:,[0,1]],tri[:,[1,2]],tri[:,[2,0]]),axis=0)
    edge=np.unique(np.sort(edge,axis=1),axis=0)
    tail,head=np.concatenate((edge,edge[:,::-1]),axis=0).T
    length=norm(xyz[tail]-xyz[head])
    for _ in range(2):
        k=np.exp(-((1-(n[head]*n[tail]).sum(axis=1))/.155+(length/1.65)**2))
        mean=np.zeros_like(n)
        np.add.at(mean,tail,n[head]*k[:,None])
        n=unit(.69*n+.31*unit(mean))
    # Keep exact -Z wherever the entirety of the neighboring ring is flat.
    contact=xyz[:,2]==0
    contact[tail[~contact[head]]]=False
    n[contact]=[0,0,-1]
    w=1-blend(pos[:,2],4.95,8.45)
    w*=np.maximum(1-blend(pos[:,0],36.2,39.5),blend(pos[:,0],40,48))
    j=np.flatnonzero(w[inv]>0)
    assert np.min(norm(n[inv[j]]))>.99999
    return dict(ids=sel[j].astype(np.int32),normals=n[inv[j]].astype(np.float32),
                weight=w[inv[j]].astype(np.float32))

def save(path,**values):
    if path.exists():
        with np.load(path) as existing:
            assert all(np.array_equal(v,existing[k]) for k,v in values.items())
    else:
        np.savez_compressed(path,**values)

if __name__=="__main__":
    i,q=proposal()
    c=compare(i,q)
    print("changed vertices, faces",len(i),len(c['t']))
    assert (c["angle"]<70).all() and (c["ratio"]>.40).all()
    assert np.all(read("mat")[c["loc"][c["active"]]]==16)
    assert np.all(read("zone")[c["loc"][c["active"]]]==16)
    assert np.array_equal(q[:,:2],read("co")[i,:2]) and np.min(c['after'][:,2])==0
    nr=normal_layer(c)
    assert np.isin(i,nr["ids"]).all()
    print("normal layer",len(nr['ids']))
    save(ROOT/'patch.npz',ids=i,co=q)
    save(ROOT/'normals.npz',**nr)
