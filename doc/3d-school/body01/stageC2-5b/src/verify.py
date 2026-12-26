"""Verify C25B delivery against retained inputs, comparison cameras and decoded browser data. No writes."""
from pathlib import Path
import ast,base64,csv,gzip,hashlib,json,re
import numpy as np
from PIL import Image
D=Path(__file__).resolve().parents[1]
def sha(f):
 with f.open('rb') as s:return hashlib.file_digest(s,'sha256').hexdigest()
def read(n):return json.loads((D/n).read_text())
opened=read('records/reopened.json')
qa=read('qa/reopened_fe14115348b6.json')
a=read('records/assembly.json')
assert sha(D/'model'/opened['project'])==opened['sha256']==qa['sha256']
assert len(list(D.rglob('*.blend*')))==1 and opened['mesh_count']==22
assert opened['instances']==a['triangles']==sum(a['objects'].values())==20124870
assert opened['new_parts_uv_and_arrays_identical'] and len(opened['accessories'])==5
assert sum(x['triangles'] for x in opened['accessories'].values())==790908
assert len(opened['packed'])==6 and all(x==[4096,4096] for x in opened['packed'].values())
assert qa['triangles']==5199434 and all(qa['comparison_to_assembled_npz'].values())
assert qa['material_ids_match_mix'] and opened['carrier_normals']
assert sha(D/'records/frozen_equal.json')=='ce098d8720d030349b78132655f4c1f5baccdbdf3f7dc1dbc938b1510c7d0906'
assert a['carrier']==read('records/carrier.json')
r=a['carrier']
assert sha(D.parent/'stageC2-5/model'/r['host_source'])==r['host_sha256']
assert r['kept']==5131621 and r['belt_residual_reclassified']==0 and r['join_edges']==619
assert sha(D/'records/mix.npz')==a['transition']
for p,h in r['inputs'].items():assert sha(D/p)==h,p
g=read('qa/final_world_30212063ebc0.json')
for p,h in g['inputs'].items():assert sha(D/p)==h,p
for k,v in g['self_checks'].items():
 assert v['zero_area']==v['duplicate_faces']==v['self']['abnormal_pairs']==0
for v in [g['body_self'],read('qa/final_local_6ba577fe7158.json')['body_self']]:
 assert not v['new_body_degenerates'] and v['zero_area']==74 and v['self']['abnormal_pairs']==4 and v['all_abnormal_pairs_match_host']
with (D/'qa/distances.csv').open(encoding='utf-8-sig') as s:rows=list(csv.DictReader(s))
assert len(rows)==21
assert all(float(t['最小距离_BU'])>0 and t['穿插']==t['共面重叠']==t['贴触']=='0' for t in rows)
legs=read('legs/audit.json')
assert legs['y_negative_white_wrap'] and legs['y_positive_dark_stocking']
spec=read('records/cameras.json')
keys=set(spec)|{'belt_clay','buckle_clay','side_clay'}
assert len(keys)==23 and opened['lights']==4
for sub in ['before','after']:
 files=list((D/'review'/sub).glob('*.png'))
 assert {f.stem for f in files}==keys
 for f in files:
  with Image.open(f) as im:assert list(im.size)==spec[f.stem.split('_')[0]]['px']
 for shot,info in read('materials/finished.json')[sub].items():
  assert sha(D/'review'/sub/(shot+'.png'))==info['sha256']
for im in D.rglob('*.png'):
 with Image.open(im) as f:f.verify()
for p in D.rglob('*.py'):ast.parse(p.read_text())
ids=0
for f in D.rglob('*.md'):
 for ref in re.findall(r'\]\(([^)]+)\)',f.read_text()):
  if '://' in ref:continue
  p=(f.parent/ref.split('?')[0].split('#')[0]).resolve()
  assert p.is_relative_to(D.parents[3]) and p.exists(),(f,ref)
  ids+=1
web=read('records/viewer.json')
for p,h in web['source_sha256'].items():assert sha(D/p)==h,p
assert web['triangles']['C25B']==a['triangles'] and web['triangles']['C25']==19308312
assert sha(D/'viewer.html')==web['sha256']
page=(D/'viewer.html').read_bytes()
for key,r in web['layers'].items():
 token=('id="'+key+'">').encode();start=page.index(token)+len(token)
 val=base64.b64decode(page[start:page.index(b'</script>',start)],validate=True)
 if r['gz']:val=gzip.decompress(val)
 assert len(val)==r['size'] and hashlib.sha256(val).hexdigest()==r['sha'],key
assert b'index.html' in page and 'viewer.html' in (D/'index.html').read_text()
assert read('records/status.json')['sha256']==opened['sha256']
assert read('records/status.json')['credits']['spent_here']==0
manifest=D/'records/delivery.sha256';n=0
if manifest.exists():
 for ln in manifest.read_text().splitlines():
  h,f=ln.split('  ',1);assert sha(D/f)==h,f;n+=1
print('C25B PASS',a['triangles'],'triangles | 21 gaps | 23 pairs |',ids,'links |',len(web['layers']),'embedded layers |',n,'checksummed files')
