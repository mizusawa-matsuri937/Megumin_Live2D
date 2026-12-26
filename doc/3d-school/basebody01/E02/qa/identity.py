"""Check contours under fixed registered cameras. No warp, paint or rescale."""
from pathlib import Path
import json,numpy as np
import subprocess
from scipy.spatial import cKDTree
from scipy.ndimage import binary_fill_holes,binary_erosion
E=Path(__file__).resolve().parents[1];O=E.parent/'E01';A=E.parents[1]/'assembly03'
spec=json.loads((E/'records/shots.json').read_text());old=json.loads((O/'records/shots.json').read_text())
def sample(base,k):
 path=base/('review/color/'+k+'.png')
 blob=subprocess.check_output(['python3','-B','-c',"import sys;from PIL import Image;im=Image.open(sys.argv[1]);assert im.size==(1440,2560);sys.stdout.buffer.write(im.convert('RGB').tobytes())",str(path)])
 return np.frombuffer(blob,dtype='u1').reshape(2560,1440,3).astype('i2')
def boundary(q):
 mask=np.any(np.abs(q-np.array([222,226,234],'i2'))>16,axis=2)
 m=binary_fill_holes(mask);p=m&~binary_erosion(m)
 return np.argwhere(p)
def score(a,b):
 ds=np.concatenate([cKDTree(a).query(b)[0],cKDTree(b).query(a)[0]])
 return dict(n=len(ds),mean=float(ds.mean()),p95=float(np.percentile(ds,95)),max=float(ds.max()),over4=int((ds>4).sum()))
report={'method':'Full-size exterior boundary, max RGB deviation from the studio background >16. 4-neighbour erosion. Symmetric nearest distances. A03 reference cropped to rows 43..479 at actual size.','frames':{}}
for k,s in spec.items():
 if 'angle'not in s:continue
 assert s['m']==old[k]['m'] and s['scale']==old[k]['scale']
 a=sample(O,k);b=sample(E,k);c=sample(A,k)
 assert a.shape==b.shape==c.shape==(2560,1440,3)
 x=boundary(a);y=boundary(b);z=boundary(c)
 def top(v):return v[(v[:,0]>=43)&(v[:,0]<480)]
 report['frames'][k]={'E01_full':score(x,y),'A03_top':score(top(z),top(y)),'rgb_MAE':float(abs(a-b).mean()),'pixels_absolute_delta_over12':int((abs(a-b)>12).any(2).sum())}
assert len(report['frames'])==24
for ref in ['E01_full','A03_top']:
 d=[item[ref]for item in report['frames'].values()]
 report[ref]=dict(comparisons=sum(x['n'] for x in d),worst_p95=max(x['p95'] for x in d),max=max(x['max']for x in d),over4=sum(x['over4']for x in d))
 print(ref,report[ref])
(E/'qa/identity.json').write_text(json.dumps(report,indent=1))
