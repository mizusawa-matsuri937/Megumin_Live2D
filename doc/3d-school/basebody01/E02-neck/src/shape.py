"""Fair a posterior strip in world coordinates while retaining its original connectivity."""
import json
from pathlib import Path
import numpy as np
from scipy.ndimage import gaussian_filter1d
from scipy.interpolate import CubicSpline
P=Path(__file__).resolve().parents[1]
d=np.load(P/'work/neck.npz')
v=d['v'].astype(float)*1000
f=d['f']
origin=np.array([42.,0.])
e=np.vstack([f[:,[0,1]],f[:,[1,2]],f[:,[2,0]]])
x,y=v[e].transpose(1,0,2)
th=np.linspace(-np.pi,np.pi,720,endpoint=False)
def sample(z):
 mask=(x[:,2]<z)&(y[:,2]>=z)
 p,q=x[mask],y[mask];p+=(q-p)*((z-p[:,2])/(q-p)[:,2])[:,None]
 p=p[:,:2]-origin;t=np.arctan2(p[:,1],p[:,0])
 return np.interp(th,t,np.linalg.norm(p,axis=1),period=2*np.pi)
def fn(z,spread=1.75):
 a=gaussian_filter1d(sample(z),spread*2,mode='wrap')
 return CubicSpline(np.r_[th,np.pi],np.r_[a,a[0]],bc_type='periodic')
def smooth(a,lo,hi):
 r=np.clip((a-lo)/(hi-lo),0,1)
 return r**3*(10-15*r+6*r**2)
def sculpt(name,lo,hi,volume,feather,side,wrap):
 axis=v[:,:2]-origin
 r=np.linalg.norm(axis,axis=1)
 a=np.arctan2(axis[:,1],axis[:,0])
 degrees=abs(np.rad2deg(a))
 z=v[:,2]
 a0=fn(lo)(a);a1=fn(hi)(a)
 s0=(fn(lo+.6)(a)-fn(lo-.6)(a))/1.2
 s1=(fn(hi+.8)(a)-fn(hi-.8)(a))/1.6
 l=hi-lo
 t=np.clip((z-lo)/l,0.,1.)
 size=a0-a1+s1*l
 expo=np.clip(l*(s1-s0)/np.maximum(size,.35),1.3,7.5)
 fair=a1+(z-hi)*s1+size*(1.-t)**expo
 fair+=volume*64*t**2*(1-t)**4*smooth(degrees,82,120)*(1-.75*smooth(degrees,152,180))
 weight=smooth(z,lo,lo+2.8)*smooth(z,949.95,hi-2.0)*smooth(degrees,side,wrap)
 # This limit only selects the outer shell and never changes height or orientation of the tangent frame.
 move=weight*(fair-r)*feather
 w=v.copy()
 w[:,:2]+=move[:,None]*axis/np.maximum(r[:,None],1e-9)
 out=(w*.001).astype('f');prev=d['v'];chg=np.any(out!=prev,axis=1)
 assert chg.any() and z[chg].min()>924 and z[chg].max()<950
 assert np.array_equal(prev[:,2],out[:,2])
 def normals(p):
  t=p[f].astype(float);n=np.cross(t[:,1]-t[:,0],t[:,2]-t[:,0]);L=np.linalg.norm(n,axis=1)
  return n/L[:,None],L
 n0,L=normals(prev);n1,L1=normals(out)
 angles=np.einsum('ij,ij->i',n0,n1)
 assert angles.min()>.68 and (L1/L).min()>.5
 print(name,chg.sum(),round(move.min(),4),round(move.max(),4),round(angles.min(),5),round((L1/L).min(),5))
 np.savez_compressed(P/f'work/{name}.npz',v=out)
if __name__=='__main__':
 sculpt('taper',926.1,948.4,0.,1.,47,93)
 sculpt('rounded',926.1,948.4,.46,1.,50,98)
 sculpt('gentle',926.1,948.4,.28,.85,54,99)

