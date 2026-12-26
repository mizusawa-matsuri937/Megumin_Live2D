"""Continuous data transfer for layered garments. Every value is a normalized
local interpolation of existing Tripo FBX groups. No bone inference, no new weights painted."""
import sys,json,hashlib
import numpy as np
from pathlib import Path
from scipy.spatial import cKDTree
from scipy.sparse import csr_matrix
P=Path(__file__).resolve().parents[1];W=P/'work'
q=np.load(W/'tripo-weights.npz');v=q['v'].astype('d');f=q['f'];w=q['w'].astype('d');names=q['names']
# Surface quadrature compensates for the much denser sampling of hair and fingertips.
x,y,z=v[f].transpose((1,0,2));areas=np.linalg.norm(np.cross(y-x,z-x),axis=1)
area=np.bincount(f.ravel(),np.repeat(areas/6,3),minlength=len(v))
assert np.max(abs(w.sum(1)-1))<1.e-5
tree=cKDTree(v)
def smooth(u):
 a=np.clip(u,0,1);return a*a*(3.-2.*a)
def project(p):
 rows=[]
 for lo in range(0,len(p),8000):
  a=p[lo:lo+8000]
  x,y,z=a.T
  sd=.011+.004*smooth((z-.4)/.13)-.003*smooth((z-.73)/.12)
  sd-=.004*smooth((.155-z)/.09)
  sd*=1-.35*smooth((z-.88)/.07)
  d,i=tree.query(a,k=144,workers=4)
  # Compact support and continuous taper at the neighbour boundary.
  alpha=area[i]*np.exp(-.5*((d**2-d[:,0:1]**2)/(sd*sd)[:,None]))*(1-(d/d[:,-1:])**4)**2
  A=csr_matrix((alpha.ravel(),i.ravel(),np.arange(len(a)+1)*i.shape[1]),shape=(len(a),len(v)))
  r=A@w;r/=r.sum(1)[:,None];r[r<1.e-6]=0;r/=r.sum(1)[:,None];rows.append(r.astype('f'))
 return np.vstack(rows)
d=np.load(P.parent/'E02-neck/work/body.npz');V=d['V']
assert hashlib.sha256(V).hexdigest()==json.loads((P.parent/'CURRENT.json').read_text())['surface_sha256']
for key in ['body','shirt','shorts']+[f'shoe{s}{i}' for s in 'LR' for i in range(8)]:
 p=V if key=='body' else np.load(W/(key+('_eval'if key in ['shirt','shorts']else '')+'.npz'))['v']
 ids=np.arange(len(p),dtype='i')
 if key=='body':ids=ids[(np.abs(p[:,1])<.145)|(p[:,2]>.609)]
 a=p[ids];r=project(a)
 blend=np.where(np.abs(a[:,1])>.145,smooth((a[:,2]-.609)/.042),1.) if key=='body' else np.ones(len(a))
 np.savez_compressed(W/('transfer_'+key+'.npz'),names=names,w=r,ids=ids,blend=blend,source=hashlib.sha256(p).hexdigest())
 print(key,len(ids),np.max(abs(r.sum(1)-1)),flush=True)
