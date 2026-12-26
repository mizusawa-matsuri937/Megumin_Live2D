"""R2 neck. World-coordinate correction before bone deformation. No Blender load."""
from pathlib import Path
import json,runpy,numpy as np
from scipy.interpolate import CubicSpline
from functools import lru_cache
HERE=Path(__file__).resolve().parent
W=HERE.parents[2]/'work'
N=HERE.parents[3]/'E02-neck'
d=np.load(W/'shoulder.npz')
V=d['v'];F=d['f'];IDS=d['ids']
def smooth(x,a,b):
 u=np.clip((x-a)/(b-a),0,1)
 return u*u*u*(10+u*(6*u-15))
def curve(z,table):
 t,q=np.asarray(table).T
 return CubicSpline(t,q,bc_type='clamped')(np.clip(z,t[0],t[-1]))
def sculpt(v,ampl=1.,finish=955.,falloff=(94.,133.)):
 x,y,z=v.astype('d').T*1000.
 dx=x-42.
 r=np.hypot(dx,y);a=abs(np.rad2deg(np.arctan2(y,dx)))
 # Long shallow anterior throat leading toward the submental contour.
 throat=curve(z,[(905,0),(913,.18),(918,.46),(922,.91),(926,1.62),(930,2.34),(934,2.91),(938,3.39),(941,3.52),(945,3.11),(949,1.65),(finish,0)])
 # Broad narrowing through the central lateral neck. Preserve N01 posterior 120°.
 sides=curve(z,[(912,0),(921,.19),(926,.59),(930,1.27),(934,1.94),(938,2.36),(941,2.46),(945,2.06),(949,1.09),(finish,0)])
 # Diagonal transition from behind ear to sternum. Lower central fossa.
 track=17.+2.36*(z-917.)
 belt=smooth(z,914.,933.)*(1-smooth(z,943.,finish))
 scm=.38*belt*np.exp(-.5*((a-track)/15.)**2)
 notch=.33*np.exp(-.5*(a/18.)**2)*smooth(z,910.,920.)*(1-smooth(z,921.,935.))
 mix=smooth(a,20.,75.)
 loss=(throat*(1-mix)+sides*mix+notch-scm)*(1-smooth(a,*falloff))*ampl
 # Do not displace the high protective crown or the nape. All edits inward.
 loss=np.maximum(loss,0.)*(z<finish)*(1-smooth(r,39.,60.))
 p=v.astype('d').copy()
 p[:,:2]-=(.001*loss/np.maximum(r,.001))[:,None]*np.column_stack([dx,y])
 return p.astype('f')
def sections(v):
 e=F[:,[[0,1],[1,2],[2,0]]].reshape(-1,2)
 e=e[(v[e[:,1],2]>v[e[:,0],2])&(v[e[:,1],2]>.912)&(v[e[:,0],2]<.958)]
 x,y=(v.astype(float)[e]*1000).transpose(1,0,2)
 z=np.arange(914.,957.001,.125);out=[]
 for h in z:
  mask=(x[:,2]<h)&(y[:,2]>=h)
  p,q=x[mask],y[mask];p+=(q-p)*((h-p[:,2])/(q-p)[:,2])[:,None]
  p=p[:,:2]-[42.,0.]
  out.append([p[:,0].max(),p[:,0].min(),np.ptp(p[:,1]),np.ptp(p[:,0]),np.max(-.86602538824*p[:,0]+.49999991*p[:,1]),np.max(-.86602538824*p[:,0]-.49999991*p[:,1])])
 return z,np.array(out)
def measure(v):
 z,q=sections(v)
 out={'samples_BU':{str(round(t/1000,3)):(r/1000).tolist() for t,r in zip(z,q) if t%1==0}}
 for i,n in enumerate(['front','back','width','depth','r120','l120']):
  a=q[:,i]
  t=np.diff(a)/.125;th=np.rad2deg(np.arctan(a[8:]-a[:-8]));diff=abs(th[8:]-th[:-8])
  cut=(z[8:-8]>=929)&(z[8:-8]<=943)
  cut2=(z[:-1]>=929)&(z[:-1]<943)
  out[n]={'max_turn_929_943':float(diff[cut].max()),'repeated_outward_BU':float(np.maximum(t[cut2],0).sum()*.000125),'max_turn_935_955':float(diff[(z[8:-8]>=935)&(z[8:-8]<955)].max())}
 return out
@lru_cache(None)
def mesh_type():
 f=runpy.run_path(str(N/'team/02/collar.py'))['mesh_class']
 f.__wrapped__.__globals__['HERE']=HERE
 return f()
def check(v):
 dl=np.linalg.norm(v-V,axis=1);idx=np.flatnonzero(dl>0)
 def n(v):
  a,b,c=v[F].astype(float).transpose(1,0,2)
  u=np.cross(b-a,c-a);size=np.linalg.norm(u,axis=1)
  return u/size[:,None],size
 n1,l1=n(V);n2,l2=n(v);c=np.einsum('ij,ij->i',n1,n2)
 sh=np.load(W/'shirt_eval.npz');sel=F[(V[F,2]>.915).any(1)]
 m=mesh_type();shell=m(v,sel);shirt=m(sh['v'],sh['f'])
 q=shell.check(shirt);selfq=shell.check(shell,ignore_shared=True,overlap_only=True)
 changed=F[(dl[F]>0).any(1)];chg=m(v,changed).check(shirt)if len(changed) else None
 return dict(points=len(idx),triangles=len(changed),z=[float(V[idx,2].min()),float(V[idx,2].max())]if len(idx)else None,max_move_BU=float(dl.max()),normal_min_dot=float(c.min()),area_ratio_min=float(np.min(l2/l1)),area_ratio_max=float(np.max(l2/l1)),contact=q,changed_contact=chg,self=selfq)
if __name__=='__main__':
 report={}
 for k,val in [('base',0),('soft',.74),('arc',1),('narrow',1.16)]:
  v=sculpt(V,val)
  mask=np.any(v!=V,axis=1);ids=IDS[mask];old=V[mask];new=v[mask]
  assert np.array_equal(new[:,2],old[:,2]) and np.all(old[:,2]<.955)
  if k!='base':
   np.savez_compressed(HERE/(k+'.npz'),ids=ids,old=old,new=new,faces=d['faces'][mask[F].any(1)])
  report[k]=dict(geometry=check(v),profiles=measure(v))
  print(k,report[k]['geometry'],report[k]['profiles']['r120'],flush=True)
 (HERE/'shape.json').write_text(json.dumps(report,indent=1,ensure_ascii=False,allow_nan=False)+'\n')
