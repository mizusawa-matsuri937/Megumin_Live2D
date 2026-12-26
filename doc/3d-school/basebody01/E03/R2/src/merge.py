from pathlib import Path
import numpy as np,json
D=Path(__file__).resolve().parents[1]
d=np.load(D.parent/'work/shoulder.npz');raw=d['v'];ids=d['ids']
v=raw.copy()
for f in json.loads((D/'records/sculpt.json').read_text())['parts']:
 x=np.load(D/f);ix=np.searchsorted(ids,x['ids'])
 assert np.array_equal(raw[ix],x['old'])
 v[ix]+=x['new']-x['old']
k=(v!=raw).any(1)
np.savez_compressed(D/'records/join.npz',ids=ids[k].astype('int64'),old=raw[k],new=v[k])
