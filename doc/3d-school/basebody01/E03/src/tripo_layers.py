from common import *
from pathlib import Path
def project(s):
 res={}
 for o in s.objects:
  k=o.get('Tripo_binding')
  if not k or not (W/('transfer_'+k+'.npz')).exists():continue
  src=np.load(W/('transfer_'+k+'.npz'))
  a=src['w'];ids=src['ids'];t=src['blend'];names=src['names']
  assert sig(coord(o))==str(src['source']),k
  assert list(o.vertex_groups.keys())==list(names)
  mix=np.flatnonzero(t<1)
  a*=t[:,None]
  for i in mix:
   for g in o.data.vertices[int(ids[i])].groups:a[i,g.group]+=g.weight*(1.-t[i])
  groups=o.vertex_groups
  # Replace the transfer on this subset only. Direct Tripo samples survive on finger branches.
  for g in groups:g.remove(ids.tolist())
  for g,col in zip(groups,a.T):
   add=g.add;keep=col>0
   for pt,val in zip(ids[keep].tolist(),col[keep].tolist()):add([pt],val,'REPLACE')
  o.data.update()
  res[k]=dict(source='tripo/E03_P2_rig.fbx',points=len(ids),blended=len(mix),max_difference_from_unity=float(abs(a.sum(1)-1).max()),coefficients=sig(a))
  print('Tripo layers',k,len(ids),len(mix),flush=True)
 save(P/'qa/layers.json',res)
