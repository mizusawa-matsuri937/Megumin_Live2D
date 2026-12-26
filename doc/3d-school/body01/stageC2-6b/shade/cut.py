"""Measure physical distance from each rolled edge, using the approved cut-piece UV islands."""
from pathlib import Path
from scipy.spatial import cKDTree
import numpy as np,os
D=Path(__file__).resolve().parents[1];W=Path(os.environ['C26B_TMP'])
for key in ('collar','stand','knot','blade','tailR','tailL','mantle'):
 a=np.load(D.parent/'stageC2-5/records'/(key+'.npz'))
 f,v,uv=a['faces'],a['verts'],a['uv']
 # Thickness chart is separate from the two woven faces. Identify its real boundary vertices.
 ix=np.unique(f[np.max(uv[:,:,1],axis=1)<.057])
 assert len(ix)>100
 tri,corner=np.nonzero(uv[:,:,1]>.072)
 t=np.full(len(v),.5,'f')
 t[f[tri,corner]]=(np.minimum(uv[tri,corner,0],1.-uv[tri,corner,0])-.012)/.474
 d=cKDTree(v[ix]).query(v)[0]
 # Hairline follows the real folded edge, keeping it independent of the view direction.
 w={'knot':.00035,'mantle':.00063,'collar':.00053,'blade':.00045,'tailR':.00049,'tailL':.00049}.get(key,.00048)
 edge=np.exp(-(d/w)**2)
 # The light return immediately inside the silk edging is deliberately lighter than its cut.
 gleam=np.exp(-((d-1.86*w)/(.76*w))**2)
 if key in ('blade','tailR','tailL','knot'):
  roll=np.exp(-((t-.17)/.092)**2)*.7+np.exp(-((t-.80)/.061)**2)*.32
  gleam=gleam*.67+roll*np.clip(d/w/2,0,1)
 crossed=np.where(d<.00091,edge,0)
 print(key,len(ix),int((crossed>0).sum()))
 np.save(W/('border_'+key+'.npy'),np.stack([edge,np.minimum(1,gleam)]).astype('f'))

