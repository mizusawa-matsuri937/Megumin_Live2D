"""Select a verified complete Cycles frame. Keep the original full frame for audit."""
import numpy as np,json,hashlib,os
from pathlib import Path
from PIL import Image
from shutil import copyfile
Q=Path(__file__).resolve().parent
A=Q.parent
folder=Q/'isolated'
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def read(p):
 with Image.open(p)as im:
  assert im.size==(1344,1344) and int(im.info['Frame'])==87
  return np.array(im.convert('RGB')).astype('i2')
def check():
 base=A.parent/'assembly02/review/color/claspL.png'
 official=A/'review/color/claspL.png'
 tmp=folder/'initial.png'
 old=tmp if tmp.is_file() else official
 ref=read(base);ledger=A/'records/render.jsonl'
 raw=[json.loads(r)for r in ledger.read_text().splitlines()]
 index=next(i for i,v in enumerate(raw) if v['id']=='claspL' and v['mode']=='color')
 prev=json.loads(tmp.with_suffix('.json').read_text()) if tmp.is_file() else raw[index]
 assert sha(old)==prev['sha256']
 def stats(f):
  a=read(f)
  delta=abs(a-ref).max(axis=2)
  block=a[1304:1344,927:936,:]
  return dict(digest=sha(f),rgb_930_1334=a[1334,930].tolist(),
   pure_black=int((a.max(axis=2)==0).sum()),below10=int((a.max(axis=2)<10).sum()),
   affected_median_delta=float(np.median(delta[1304:1344,927:936])),
   overall_p99_delta=float(np.percentile(delta,99)),affected_below10=int((block.max(axis=2)<10).sum()),
   peak_delta=int(delta.max()),match_to_ref=float(np.mean(delta<=4)))
 data={'baseline':stats(base),'initial':stats(old),'examined':{}}
 good=[]
 for kind in ['gpu','cpu']:
  p=folder/(kind+'.png')
  if not p.exists():continue
  row=json.loads(p.with_suffix('.json').read_text())
  assert sha(p)==row['sha256']
  assert all(row[k]==prev[k] for k in ['model_sha256','camera','scene','mode','id','frame','w','h','samples'])
  obs=stats(p);data['examined'][kind]=obs
  if obs['below10']==0 and obs['affected_median_delta']<8 and obs['overall_p99_delta']<8 and obs['peak_delta']<80:good.append((kind,p,row))
 print(json.dumps(data,ensure_ascii=False,indent=1))
 if not good:
  (folder/'pending.json').write_text(json.dumps(data,indent=2)+'\n')
  raise SystemExit(2)
 kind,p,row=good[0]
 if not tmp.exists():
  assert prev['path']==str(official.relative_to(A))
  copyfile(old,tmp)
  assert sha(tmp)==prev['sha256']
  (folder/'initial.json').write_text(json.dumps(prev,ensure_ascii=False,indent=2)+'\n')
 if sha(official)!=sha(p):
  new=folder/'checked.png';copyfile(p,new);assert sha(new)==sha(p);os.replace(new,official)
 raw[index]={**row,'path':str(official.relative_to(A))}
 new=folder/'ledger.new';new.write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n'for r in raw))
 os.replace(new,ledger)
 data['selected']=kind;data['passed']=True
 assert row['sha256']==sha(official)
 (folder/'report.json').write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')
 print('Promoted unedited same-frame output from',kind)
if __name__=='__main__':check()
