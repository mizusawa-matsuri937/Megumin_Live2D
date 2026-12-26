"""Read-only package validation. Run in the C2-5 directory, without Blender or network access."""
import ast,base64,gzip,hashlib,json,re
from pathlib import Path
from PIL import Image
D=Path(__file__).resolve().parents[1]
B=D.parent
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def read(p):return json.loads((D/p).read_text())
a=read('records/assembly.json')
m=read('records/reopened.json')
q=read('qa/mesh/reopened_c34ae5bb6419.json')
assert q['sha256']==m['sha256']==sha(D/'model'/m['file'])
assert m['triangles']==a['triangles']==sum(a['objects'].values())==19308312
assert m['mesh_count']==len(a['objects'])==17 and len(m['accessories'])==12
assert m['lamps']==4 and m['cameras']==45 and m['viewports']==17
assert len(m['packed'])==6 and all(x==[4096,4096] for x in m['packed'].values())
assert m['carrier']['retained_position_error']==m['carrier']['retained_uv_error']==0
assert all(m['carrier'][k]['uv_exact'] for k in ('lining','core','bridge'))
assert all(x['equal_position_face_zone_uv'] for x in m['accessories'].values())
assert sum(x['triangles'] for x in m['accessories'].values())==2058732
assert max(m['frozen_transforms_max_error'].values())==0
assert len(list(D.rglob('*.blend*')))==1
assert sha(D/'records/frozen_equal.json')=='09a7f69b34e128e7bd04998830734ef275cf09de541aec86a99b9763b985d1c4'
assert sha(B/'stageC2-4/model/Megumin_School_C24_H02S.blend')==a['body']['original_c24']==read('../stageC2-4/records/reopened.json')['sha256']
assert sha(B/'stageC/compatible/C01_blender.glb')==a['body']['C01']
assert sha(D/'fit/core_uv.npy')=='9eaa12286d06fcf6c4b8f45f762b1b6170a8eb0baba3283e38e3005cb230d79a'
p=read('qa/mesh/p5_c7b042e3399a.json')
for k,f in p['inputs'].items():assert sha(D/f['file'])==f['sha256']==a['pieces'][k]
for k,h in read('qa/mesh/carrier_713a01a63fa2.json')['inputs'].items():assert sha(B/k)==h
assert len(p['self_checks'])==12
for item in p['self_checks'].values():
 assert item['topology']['components']==1 and not item['topology']['with_open_boundary']
 assert item['zero_area']==item['duplicate_faces']==item['self']['abnormal_pairs']==0
pairs=p['pair_checks']+list(q['world_float32_vs_parts'].values())
assert len(set(tuple(sorted(x['test'])) for x in pairs))==len(pairs)==78
assert all(x['contact_pairs']==0 and x['min_gap_BU']>0 for x in pairs)
for view in ('world_float32','local'):
 assert q[view+'_same_topology_anomalies_as_source']
 assert q[view]['self']['abnormal_pairs']==4 and q[view]['zero_area']==96
shots=read('records/cameras.json')
keys=set(shots)|{s+'_clay' for s in ('top','front','clasp','knot','braid','tip')}
assert len(keys)==23
for d in ['before','after']:
 assert {p.stem for p in (D/'review'/d).glob('*.png')}==keys
 for k in keys:
  with Image.open(D/'review'/d/(k+'.png')) as im:assert list(im.size)==shots[k.split('_')[0]]['px']
for folder,hashes in read('records/rendered.json')['frames'].items():
 assert len(hashes)==23
 for name,h in hashes.items():assert sha(D/'review'/folder/name)==h
assert read('records/status.json')['sha256']==m['sha256']
assert read('records/status.json')['spent']==0
for p in D.rglob('*.png'):
 with Image.open(p) as im:im.verify()
c=read('material/final_samples.json')
for p,h in c['inputs'].items():assert sha(D.parents[3]/p)==h,p
for p in D.rglob('*.py'):ast.parse(p.read_text())
links=0
for f in D.rglob('*.md'):
 for url in re.findall(r'\]\(([^)]+)\)',f.read_text()):
  if '://' in url:continue
  p=(f.parent/url.split('#')[0].split('?')[0]).resolve()
  assert p.is_relative_to(D.parents[3]) and p.exists(),(f,url)
  links+=1
web=read('records/viewer.json')
assert web['triangles']['C25']==m['triangles'] and web['triangles']['C24']==16939696
assert web['sha256']==sha(D/'viewer.html')
for p,h in web['source_sha256'].items():assert sha(D/p)==h,p
html=(D/'viewer.html').read_bytes()
for k,layer in web['layers'].items():
 tag=('id="'+k+'">').encode()
 i=html.index(tag)+len(tag)
 buf=base64.b64decode(html[i:html.index(b'</script>',i)],validate=True)
 if layer['gz']:buf=gzip.decompress(buf)
 assert len(buf)==layer['size'] and hashlib.sha256(buf).hexdigest()==layer['sha'],k
assert b'index.html' in html and 'viewer.html' in (D/'index.html').read_text()
counts=0
manifest=D/'records/delivery.sha256'
if manifest.exists():
 for ln in manifest.read_text().splitlines():
  h,p=ln.split('  ',1)
  assert sha(D/p)==h,p
  counts+=1
print('C25 |',m['triangles'],'triangles |',len(pairs),'pairs | 23 + 23 frames |',len(web['layers']),'web layers |',links,'links |',counts,'checksummed files')
