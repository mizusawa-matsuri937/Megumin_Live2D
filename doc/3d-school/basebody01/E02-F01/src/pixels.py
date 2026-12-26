"""Read PNG pixel values only. Check all stills, pairs and upper-body silhouette registration."""
from pathlib import Path
import numpy as np
from PIL import Image
from collections import Counter
import json, sys, hashlib
P=Path(__file__).resolve().parents[1]
def get(p):
 with Image.open(P/p) as im:
  assert im.mode=='RGB'
  return np.array(im)
def measure(key):
 p='review/color/'+key+'.png';q='review/e02/'+key+'.png'
 a=get(p);b=get(q)
 assert a.shape==b.shape==(2560,1440,3)
 def edges(a):
  diff=np.max(np.abs(a[:1800].astype('i2')-[222,226,234]),axis=-1)>16
  y=np.flatnonzero(np.any(diff,axis=1))
  return y,np.column_stack([np.argmax(diff[y],axis=1),1439-np.argmax(diff[y,::-1],axis=1)])
 y,x=edges(a);yy,xx=edges(b)
 common,i,j=np.intersect1d(y,yy,return_indices=True)
 assert len(common)>1480
 errs=np.abs(x[i]-xx[j])
 return dict(nrows=len(common),first_non_background=[int(y[0]),int(yy[0])],
             max_head_width=[int(np.ptp(v[t<480],axis=1).max()+1) for v,t in [(x,y),(xx,yy)]],
             mean=float(errs.mean()),p95=float(np.percentile(errs,95)),maximum=int(errs.max()),
             upper_rgb_mean_delta=float(abs(a[:1800].astype('i2')-b[:1800]).mean()))
def check():
 rows={r['path']:r for r in map(json.loads,(P/'records/frames.jsonl').read_text().splitlines())}
 assert len(rows)==157
 groups=Counter();proof={};keys=[]
 for path,r in rows.items():
  p=P/path;raw=p.read_bytes();assert hashlib.sha256(raw).hexdigest()==r['sha256']
  assert r['engine']=='CYCLES' and r['device']=='GPU'
  a=get(path);assert a.shape==(r['h'],r['w'],3)
  pixels=int((a.max(2)==0).sum())
  span=int(np.ptp(a))
  assert span>=28,(path,span)
  proof[path]=dict(black_pixels=pixels,range=span,bytes=len(raw))
  g=p.parent.name;groups[g]+=1
  if g=='color' and p.stem.startswith(('bare_','shoe_')):keys.append(p.stem)
 print(groups,'black',[(k,v['black_pixels'])for k,v in proof.items()if v['black_pixels']][:25])
 assert len(keys)==12
 compare={n:measure(n)for n in sorted(keys)}
 r={'checked':len(rows),'groups':dict(groups),'bytes':sum(k['bytes']for k in proof.values()),
    'black_pixels':sum(k['black_pixels']for k in proof.values()),'frames':proof,
    'identity':compare,'identity_scope':'E02 与 E02-F01 同机位同尺寸全身图，取第 0–1799 行，即世界 Z 大于约 0.329 BU。与背景 RGB 222/226/234 任一通道差超过 16 时取前景行左右边，比较共同有效行。头发外宽取前 480 行各行最大宽。'}
 (P/'qa/pixels.json').write_text(json.dumps(r,ensure_ascii=False,indent=1)+'\n')
 print('Upper row error max',max(v['maximum'] for v in compare.values()),'p95',max(v['p95']for v in compare.values()))
 print('Front head widths',compare['bare_front']['max_head_width'])
if __name__=='__main__':check()
