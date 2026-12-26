"""Contour regression at the actual camera and its reflected view, using triangle-plane cuts."""
import sys,json,runpy,hashlib
import numpy as np
from pathlib import Path
P=Path(__file__).resolve().parents[1];B=P.parent;I=B/'E02-integrated'
d=np.load(P/'work/neck.npz')
cc=runpy.run_path(str(P/'team/02/collar.py'))['compare']
method=runpy.run_path(str(I/'team/03/proxies.py'))
proxy=json.loads((I/'records/joints.json').read_text())['proxies'][0]
p,pf=method['loft'](proxy)
assert proxy['key']=='neck'
shots=json.loads((B/'E02/records/shots.json').read_text())
views=['r90','r105','r120','r135','r150','r165','back','l165','l150','l135','l120','l105','l90','front']
z=np.arange(925.,953.01,.125)
aim=np.array([shots[k]['m']for k in views])[:,:2,0].T
def evaluate(v):
 v=v.astype('f')
 check=cc(v);tri=v[d['f']].astype(float)
 assert check['original_clearance_retained'] and not check['contacts'] and not check['self_contacts'] and not check['nonpositive_normal_dots']
 check['proxy_separation_below_0001_BU']=method['intersections'](tri,p[pf],margin=.0001)
 assert check['proxy_separation_below_0001_BU']==0
 u,w=(1000*v.astype(float))[d['f'][:,[[0,1],[1,2],[2,0]]].reshape(-1,2)].transpose(1,0,2)
 samples=[]
 for height in z:
  m=(u[:,2]<height)&(w[:,2]>=height);a=u[m];b=w[m];a+=(b-a)*((height-a[:,2])/(b-a)[:,2])[:,None]
  proj=(a[:,:2]-[42.,0.])@aim
  samples.append(np.stack([proj.min(0),proj.max(0)]))
 samples=np.asarray(samples)
 scores={}
 for i,k in enumerate(views):
  # Positive means outward on either side. Sample the rear contour.
  vals=-samples[:,0,i] if k.startswith('r') else samples[:,1,i]
  t=np.diff(vals)/.125
  theta=np.rad2deg(np.arctan((vals[8:]-vals[:-8])))
  delta=np.abs(theta[8:]-theta[:-8])
  mask=(z[:-1]>=929)&(z[:-1]<943)
  scores[k]=dict(max_outward_slope=float(t[mask].max()),max_one_step_turn_deg=float(delta[(z[8:-8]>=929)&(z[8:-8]<=943)].max()),
   repeated_outward_BU=float(np.maximum(t[mask],0).sum()*.000125))
 return dict(scores=scores,checks=check,local_sha256=hashlib.sha256(v).hexdigest()),samples
if __name__=='__main__':
 for name in sys.argv[1:]:
  tab,samples=evaluate(np.load(P/f'work/{name}.npz')['v'])
  print(name,tab['scores']['r120'],tab['scores']['l120'])
  (P/f'qa/{name}.json').write_text(json.dumps(tab,indent=1,ensure_ascii=False)+'\n')
  np.savez_compressed(P/f'qa/{name}-profiles.npz',profiles=samples,z=z,views=views)
