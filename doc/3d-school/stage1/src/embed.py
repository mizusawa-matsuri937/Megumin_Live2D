"""Package the evaluated 3D scene for offline inspection. Only static geometry."""
import numpy as np,hashlib,json,zlib,base64,sys
from pathlib import Path
s=Path(__file__).resolve().parent
d=s.parent
base=d/sys.argv[1]
data=np.fromfile(base.with_suffix('.tri'),dtype='<f4').reshape(-1,23)
items=json.loads(base.with_suffix('.json').read_text())
mode=['face','hair','hat','body','boots','uniform','coat','shawl']
parts=np.repeat([mode.index(x['part']) for x in items.values()],[x['tri'] for x in items.values()])
assert len(data)==len(parts)
order=parts.argsort(kind='stable')
data=data[order]
pos=data[:,:9].reshape(-1,3)-[0.,0.,820.]
nor=data[:,9:18].reshape(-1,3)
assert np.max(np.abs(pos))<1024
raw=np.zeros((len(pos),16),'u1')
raw[:,:6]=np.rint(pos*32).astype('<i2').view('u1')
raw[:,6:9]=np.rint(nor.clip(-1,1)*127).astype('i1').view('u1')
raw[:,9:12]=np.rint(data[:,18:21].repeat(3,axis=0)).clip(0,255)
raw[:,12:14]=np.rint(data[:,21:23].repeat(3,axis=0)*127).clip(0,255)
payload=base64.b64encode(zlib.compress(raw,7)).decode('ascii')
sizes=[int((parts==i).sum()*3) for i in range(len(mode))]
template=(s/'viewer.template.html').read_text()
html=template.replace('%%BYTES%%',payload).replace('%%RANGES%%',json.dumps(sizes)).replace('%%TRIS%%',f'{len(data):,}')
(d/'School_Review.html').write_text(html)
print(len(payload),sizes)
