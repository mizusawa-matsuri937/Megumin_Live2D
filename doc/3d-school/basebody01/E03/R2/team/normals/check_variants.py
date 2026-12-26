"""Read-only geometric comparison outside the production mask path."""
import numpy as np,json,sys,tempfile,os
from analyse import HERE,E,evaluate
with tempfile.TemporaryDirectory(dir=HERE)as tmp:
 tempfile.tempdir=tmp;os.environ.update(TMPDIR=tmp,TEMP=tmp,TMP=tmp,CLANG_MODULE_CACHE_PATH=tmp+'/clang')
 for opt in sys.argv[1:]:
  d=np.load(E/'work/shoulder.npz');raw=d['v'];ids=d['ids']
  v=raw.copy()
  for f in [HERE.parent/'neck/fair.npz',HERE.parent/f'jaw/jaw_{opt}.npz']:
   x=np.load(f);ix=np.searchsorted(ids,x['ids'])
   assert np.array_equal(raw[ix],x['old'])
   v[ix]+=x['new']-x['old']
  keep=(v!=raw).any(1)
  path=HERE/f'combo_{opt}.npz'
  np.savez_compressed(path,ids=ids[keep],old=raw[keep],new=v[keep])
  result=evaluate(path)['result']
  (HERE/f'combo_{opt}.json').write_text(json.dumps(result,indent=1))
