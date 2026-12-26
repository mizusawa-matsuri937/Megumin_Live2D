"""Resolve the light-pink outer drape and its two returns on the existing skirt.
All coordinates are in the static garment's local frame plus its original translation.
No camera or view-dependent shader. Only current skirt_inner triangles can be lightened.
"""
from pathlib import Path
import numpy as np,os,sys,json,hashlib
D=Path(__file__).resolve().parents[1];W=Path(os.environ['C25C_TMP'])
def step(x):
 u=np.clip(x,0.,1.)
 return u*u*(3.-2.*u)
def inverse(w):
 return .31+.38*(.5-np.sin(np.arcsin(1.-2.*np.clip(w,0,1))/3))
def choose(variant):
 src=np.load(W/'front.npz')
 x,y,z=(src['verts'].astype('d')*1000.).T
 # Local horizontal boundaries measured on the front, in milli-BU. Their width shrinks
 # as the two outside pleats converge. Avoid assigning a single dark dye to the opening.
 h=np.array([570,580,590,600,610,618,622,628,636,646,656,662,669,675,681])
 c=np.array([ 2.1,1.9,1.8,1.6,1.4,1.2,1.1,1.,.95,1.,1.1,1.55,1.6,1.7,1.7])
 hw=np.array([.1,2.1,4.15,5.8,7.8,9.65,10.5,11.95,13.55,15.6,18.1,18.9,20.0,20.6,21.])
 center=np.interp(z,h,c);width=np.interp(z,h,hw)
 r=abs(y-center)
 along=(664.2-z)/90.
 refd=[-.20,0,.11,.21,.29,.40,.45,.48,.513,.60,1]
 refw=[1.,.914,.84,.71,.61,.40,.27,.13,0.,-.46,-1.]
 front=step((x-77.)/2.0)
 if variant=='ref':
  boundary=width*np.interp(along,refd,refw)
  light=step(.5+(boundary-r)/(2.2+.122*(664.-np.minimum(z,664.))))
 elif variant=='soft':
  boundary=width*np.interp(along,refd,refw)
  ramp=3.1+3.8*step((along-.10)/.42)
  light=step(.5+(boundary-r)/ramp)
  # Soften reflected fill at the dark edges. The inner valley stays shaded by the actual cloth.
  light+=.31*(1-light)*step((width-r+.70)/2.)*(1.-step((along-.43)/.31))
 elif variant=='natural':
  light=step((width-r+.40)/2.3)*(1.-step((along-.27)/.54))
 else:raise ValueError(variant)
 light*=front*step((z-591.)/8.)*(1-step((z-670.0)/4.6))
 f=src['faces'];ms=src['mat'];orig=src['zone']
 key=(orig==1)&np.isin(ms,[1,23])&(light[f].max(1)>1.e-4)
 f=f[key];ms=ms[key]
 raw=src['w'][key].astype('d')
 prior=np.where((ms==1)[:,None],1.,step((raw-.31)/.38))
 weight=prior*(1.-light[f])
 assert (weight<=prior+1e-7).all()
 mat=np.where(weight.max(1)<1e-5,0,23)
 blend=inverse(weight);blend[weight<1.e-6]=0;blend[weight>.999999]=1.
 chosen=src['ids'][key].astype('i')
 curves=(src['verts'][f]*1000.).reshape(-1,3)
 assert (curves[:,2].min()>580. and curves[:,2].max()<680. and abs(curves[:,1]).max()<25. and curves[:,0].min()>74.)
 print(variant,'triangles',len(chosen),'pure',int((mat==0).sum()),'mixed',int((mat==23).sum()),'bounds',curves.min(0),curves.max(0))
 np.savez_compressed(W/(variant+'.npz'),ids=chosen,weight=weight.astype('f'),mix=blend.astype('f'),mat=mat.astype('i'),prior=ms.astype('i'),old_w=raw.astype('f'),zone=(weight.mean(1)>=.5).astype('i'))
if __name__=='__main__':
 for name in ('ref','soft','natural'):choose(name)
