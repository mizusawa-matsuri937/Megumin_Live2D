import numpy as np, json,sys
from hair_check import _geom,ROOT
from pathlib import Path
def check(path):
 g=_geom(); p=np.load(path);ms={k:g.Mesh(p[k+'_v'],p[k+'_f'])for k in ('body','shirt','shorts')};res={}
 for a,b in [('body','shirt'),('body','shorts'),('shirt','shorts'),('shirt','shirt'),('shorts','shorts')]:
  r=ms[a].check(ms[b],ignore_shared=(a==b),overlap_only=(a==b));res[a+'-'+b]=r
  print(a,b,r['contacts'],r.get('distance_BU'),*[np.round(r[k],5).tolist()for k in ('sample_min','sample_max')if k in r])
 return res
if __name__=='__main__':
 for mode in ('K','S'):
  r=check(ROOT/f'work/support_{mode}.npz');(ROOT/f'qa/mesh/kit_{mode}.json').write_text(json.dumps(r,indent=2))
