from pathlib import Path
import numpy as np,os
from scipy import ndimage as ndi
from scipy.interpolate import CubicSpline as CS, PchipInterpolator as P
D=Path(__file__).resolve().parents[1]
W=Path(os.environ.get('C25_TMP',str(D/'records')))
out=D/'records'
def ease(a,b,u):
 r=np.clip((u-a)/(b-a),0,1);return r*r*(3-2*r)
def G(x,w):return np.exp(-(x/w)**2)
def soft_max(a,b,r=2.5):return np.maximum(a,b)+.25*r*np.maximum(1-abs(a-b)/r,0)**2
def fill(x,sig=(2,2),mode='nearest'):
 u=ndi.distance_transform_edt(np.isinf(x),return_indices=True,return_distances=False)
 return ndi.gaussian_filter(x[tuple(u)],sig,mode=mode)
def sample():
 d=np.load(out/'core.npz')
 q=d['verts'].astype(float)*1000
 # High-resolution depth LUTs, including face barycentres.
 x,y,z=np.vstack((q,q[d['faces']].mean(1))).T
 rr=np.full((1440,965),-np.inf);fr=np.full((1281,965),-np.inf)
 k=np.clip(np.rint((z-710)*4).astype(int),0,964)
 ang=np.arctan2(y,x-33);r=np.hypot(x-33,y)
 np.maximum.at(rr,(np.rint(ang*720/np.pi).astype(int)%1440,k),r)
 take=x>32.
 np.maximum.at(fr,(np.rint((y[take]+160)*4).astype(int),k[take]),x[take])
 rr=fill(np.concatenate([rr[-40:],rr,rr[:40]]),(.95,1.1))[40:-40]
 fr=fill(fr,(1.2,1.1))
 np.savez(W/'surface.npz',rr=rr,fr=fr)
if __name__=='__main__':sample()
source=np.load(W/'surface.npz');rr=source['rr'];fr=source['fr']
def radius(a,z):
 a,z=np.broadcast_arrays(a,z)
 return ndi.map_coordinates(rr,np.array([np.mod(a*720/np.pi,1440),np.clip((z-710)*4,0,964)]).reshape(2,-1),order=1,mode='nearest').reshape(a.shape)
def front(y,z):
 y,z=np.broadcast_arrays(y,z)
 return ndi.map_coordinates(fr,np.array([(y+160)*4,(z-710)*4]).reshape(2,-1),order=1,mode='nearest').reshape(y.shape)
if __name__=='__main__':
 k=np.load(D/'fit/curves.npz')
 sel=np.arange(0,361,30);a=np.deg2rad(sel/2)
 for label in ('top','bottom','rope_center_est'):
  xyz=k[label][sel]*1000
  r=np.hypot(xyz[:,0]-33,xyz[:,1])
  print(label,'span from core',np.round(r-radius(a,xyz[:,2]),1))
 for z in [711,725,745,763,780,797,807,819,829,842,855,867,880,895,903,910,916,920,927,930,935,944]:
  print(z,front(np.arange(0,41,5),z).round(1))
