"""Check evidence, selected identities and image provenance for C2-2. No writes, MCP or UI actions."""
import json,hashlib,subprocess,ast,sys,re
from pathlib import Path
from PIL import Image
D=Path(__file__).resolve().parents[1];B=D.parent;R=B.parents[2]
def h(f):
 with f.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()
def manifest(path,root):
 files=[]
 for ln in path.read_text().splitlines():
  key,src=ln.split(None,1)
  f=(root/src.strip()).resolve()
  assert f.is_relative_to(B) or f.is_relative_to(R/'doc/3d-school/stage1g/blender_d02') or f==R/'doc/3d-school/stage1g/refined/04/front.png' or f.is_relative_to(R/'Megumin_3D_Reference/00_live2d_originals')
  assert f.is_file() and h(f)==key,f
  files.append(f)
 return len(files)
def load(p):return json.loads((D/p).read_text())
assert load('records/plan.json')['tripo_spent_total']==0
assert load('records/plan.json')['budget_authorized']==700
data=load('records/manifest.json');short=load('records/shortlist.json')
book=load('records/measurements.json')
assert not data['submitted'] and len(data['archive'])==28 and len(set(a['sha256'] for a in data['archive']))==28
for a in data['archive']:
 p=D/a['file'];assert a['sha256']==h(p) and a['sha256'] in (D/a['provenance']).read_text()
 assert (D/a['prompt']).is_file() and p.stat().st_size<20*1024**2
 with Image.open(p) as im:assert im.size==(1024,1536)
for key in ['H01','H02']:
 assert set(data['proposed_inputs'][key])=={'front','left','back','right'}
 assert set(data['diagnostic_only'][key])=={'right45','left45'}
 for k,v in short[key].items():
  p=D/key/k/(v+'.png')
  item=book[key][k]
  assert item['sha256']==h(p)
  assert item['file']==str(p.relative_to(D))
  assert (D/'qa/C01'/(k+'.png')).is_file()
  if k in ('front','back'):
   tip=item['digits']['tip_little_ring_mid_index_thumb']
   assert len(tip)==5
   a,b,c,d,e=[x['native_y'] for x in tip];assert c>b>d>a>e
   assert len(item['digits']['gap_px'])>=3 and min(item['digits']['gap_px'])>0
 f,g=(book[key][k]['digits']['tip_little_ring_mid_index_thumb'] for k in ('front','back'))
 assert max(abs(x['native_y']-y['native_y']) for x,y in zip(f,g))<=1
 assert book[key]['fb']['all']>98 and book[key]['lr']['all']>98
 assert book[key]['fb']['tips']>96 and book[key]['lr']['tips']>96
js=(D/'src/view.js').read_text()
for f in ['src/view.js','records/display.js']:subprocess.run(['node','--check',str(D/f)],check=True)
urls=[]
def check(p,url):
 if url.startswith(('https:','#','http:')):return
 target=(p.parent/url.split('#')[0]).resolve()
 assert target.is_relative_to(R) and not re.search(r'/stage(?:0|1|1e|1f)/',str(target))
 assert target.exists(),(p,url)
 urls.append(target)
for p in D.rglob('*'):
 if not p.is_file():continue
 if p.suffix=='.png':
  with Image.open(p) as im:im.verify()
 if p.suffix=='.md':
  for url in re.findall(r'\]\(([^)]+)\)',p.read_text()):check(p,url)
 if p.suffix=='.json':json.loads(p.read_text())
 if p.suffix=='.py':ast.parse(p.read_text())
 assert p.suffix.lower() not in ('.glb','.blend','.blend1','.fbx')
page=D/'index.html'
for url in re.findall(r'(?:href|src)="([^"]+)"',page.read_text()):check(page,url)
for url in re.findall(r"\['([^']+\.png)',",js):check(page,url)
gallery=json.loads((D/'records/display.js').read_text().split('=',1)[-1].strip().rstrip(';'))
for k in short:
 for name,ref in short[k].items():
  target=gallery[k][name]['file']
  assert target==book[k][name]['file']
  check(page,target);check(page,Path(target).with_suffix('.txt').as_posix())
  assert (k in js)
stats=dict(locked=manifest(B/'records/source.sha256',R),stageC=manifest(B/'stageC/records/delivery.sha256',B/'stageC'),stageC2_1=manifest(B/'stageC2/records/delivery.sha256',B/'stageC2'),originals=len(data['archive']),angles=len(list(D.glob('qa/C01/*.png'))),candidate_views=8,review_oblique=4,links=len(urls),new_blends=0,credits=0)
assert [stats[k] for k in ('locked','stageC','stageC2_1')]==[17,58,112]
print(json.dumps(stats))
if (D/'records/delivery.sha256').exists():print("C2-2",manifest(D/'records/delivery.sha256',D),"OK")

