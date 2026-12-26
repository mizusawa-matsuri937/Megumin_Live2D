"""Local data for neck work. No edits to the released body or source."""
from pathlib import Path
import numpy as np,hashlib,json,os
P=Path(__file__).resolve().parents[1]
B=P.parent;I=B/'E02-integrated'
d=json.loads((I/'qa/reopened.json').read_text())
with np.load(I/'work/reopen.npz') as a:
 V=a['V'];F=a['F']
assert hashlib.sha256(V).hexdigest()==d['hashes']['xyz'] and hashlib.sha256(F).hexdigest()==d['hashes']['triangles']
def sub(v,f,z,r):
 valid=(v[:,2]>=z)&(np.abs(v[:,1])<r)
 faces=np.flatnonzero(valid[f].all(1))
 ids=np.unique(f[faces])
 return dict(v=v[ids],f=np.searchsorted(ids,f[faces]).astype('i'),ids=ids,faces=faces)
for name,val in [('neck',sub(V,F,.876,.105))]:
 np.savez_compressed(P/f'work/{name}.npz',**val)
 print(name,len(val['v']),len(val['f']),val['v'].min(0),val['v'].max(0))
with np.load(B/'E01/work/support_K.npz')as a:
 kit=sub(a['shirt_v'],a['shirt_f'],.875,.11);print('shirt',len(kit['v']),len(kit['f']))
 np.savez_compressed(P/'work/shirt.npz',**kit)
