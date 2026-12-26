"""Offline C25C validation, read only."""
import json,hashlib,base64,gzip,re,ast
from pathlib import Path
import numpy as np
from PIL import Image
D=Path(__file__).resolve().parents[1];B=D.parent/'stageC2-5b'
def sha(p):
 with p.open('rb')as f:return hashlib.file_digest(f,'sha256').hexdigest()
def read(p):return json.loads((D/p).read_text())
s=read('records/reopened.json');w=read('records/viewer.json')
assert s['base']==sha(B/'model/Megumin_School_C25B.blend')
assert s['sha256']==sha(D/'model'/s['file'])
assert s['mesh_objects']==22 and s['triangles']==20124870 and s['unlisted_changes']==0
assert s['unchanged']==sha(D/'records/unchanged.json')
assert len(list(D.rglob('*.blend*')))==1
f=np.load(D/'records/change.npz')
assert len(f['ids'])==s['changed_candidates']==w['change']['faces']==14767
assert np.all(np.diff(f['ids'])>0) and np.isin(f['prior'],[1,23]).all() and np.isin(f['mat'],[0,23]).all()
assert np.isfinite(f['weight']).all() and np.all((f['weight']>=0)&(f['weight']<=1))
for path,h in w['source_sha256'].items():assert sha(D/path)==h,path
assert w['sha256']==sha(D/'viewer.html')
web=(D/'viewer.html').read_bytes()
for k,v in w['layers'].items():
 tag=('id="'+k+'">').encode();i=web.index(tag)+len(tag)
 buf=base64.b64decode(web[i:web.index(b'</script>',i)],validate=True)
 if v['gz']:buf=gzip.decompress(buf)
 assert hashlib.sha256(buf).hexdigest()==v['sha'] and len(buf)==v['size']
for k in ['waist','trim','overall','m45','p45','belt','waist_clay']:
 with Image.open((D/'review/before' if k.endswith('_clay') else B/'review/after')/(k+'.png'))as x,Image.open(D/'review'/(k+'.png'))as y:
  assert x.size==y.size
  if k.endswith('_clay'):assert np.array_equal(np.asarray(x),np.asarray(y))
  if k=='waist':
   a,b=np.asarray(x),np.asarray(y)
   med=lambda ar,r:np.median(ar[r-3:r+4,639:646,:3],axis=(0,1))
   assert med(b,615)[1]-med(a,615)[1]>30
   for row in [830,879]:assert np.array_equal(med(a,row),med(b,row))
for p in D.rglob('*.png'):
 with Image.open(p) as im:im.verify()
for p in D.rglob('*.py'):ast.parse(p.read_text())
for p in D.rglob('*.md'):
 for url in re.findall(r'\]\(([^)]+)\)',p.read_text()):
  if '://' not in url:assert (p.parent/url.split('#')[0]).exists(),(p,url)
mf=D/'records/delivery.sha256'
count=0
if mf.exists():
 for line in mf.read_text().splitlines():
  h,p=line.split('  ',1);assert sha(D/p)==h,p
  count+=1
print('C25C OK |',s['triangles'],'triangles |',len(w['layers']),'viewer layers | 7 pairs | same clay RGB |',count,'files checked')

