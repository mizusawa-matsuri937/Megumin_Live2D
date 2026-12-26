"""Validate the sealed C2-4 package offline. No writes."""
import ast,base64,gzip,hashlib,json,re
from pathlib import Path
import numpy as np
from PIL import Image
D=Path(__file__).resolve().parents[1];B=D.parent
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def j(p):return json.loads((D/p).read_text())
m=j('records/reopened.json');z=j('records/roundtrip.json');a=j('records/assembly.json')
assert m['sha256']==z['project']==sha(D/'model'/m['project'])
assert len(list(D.rglob('*.blend*')))==1
assert sum(m['objects'].values())==16939696
assert m['light_count']==4 and m['cameras']==28 and len(m['packed'])==6
assert all(x==[4096,4096] for x in m['packed'].values())
assert all(x['max_matrix_difference']==0 for x in m['actual'].values())
assert sha(B/'stageC/compatible/C01_blender.glb')==z['C01']['source']==a['body']['C01']
assert sha(B/'stageC2-3b/model/H02-S.glb')==z['Hand.R']['source']
for k in ('C01','Hand.R'):assert z[k]['max_vertex_change']==z[k]['max_uv_change']==0
assert z['C01']['lining_uv_all_corners_equal'] and z['C01']['sleeve_max_world_delta']==0
assert z['G02']['identical_positions_and_indices']
assert j('records/status.json')['spent']==0
qa=j('qa/geometry/actual_d3c6daca7f.json')
for f in ['records/assembly.json','cuff/body.npz','records/glove.npz','fit/placement.json']:
 assert sha(D/f)==qa['inputs'][Path(f).name]
assert sha(D/'records/g01/glove.npz')==j('records/g01/glove.json')['sha256']
assert z['G02']['source']==j('records/glove.json')['sha256']==qa['inputs']['glove.npz']
for side in 'RL':
 s=qa[side];tests=[s['skin_glove'],*s['hand_sleeve'].values(),*s['glove_sleeve'].values()]
 assert len(tests)==5 and all(q['contact_pairs']==0 and q['min_gap_BU']>0 for q in tests)
 t=j('qa/geometry/assembled_self_d3c6daca7f.json')[side]
 assert t['zero_area']==0 and t['self']['abnormal_pairs']==0 and t['euler']==-8
rings=j('qa/geometry/openings_11ac996945.json')['bands']
assert len(rings)==6 and all(x['euler']==0 and x['boundary_loops']==2 for x in rings.values())
shots=j('records/cameras.json')
files=list((D/'review/renders').glob('*.png'))
assert len(files)==42 and len(set(f.stem.split('_')[0] for f in files))==28
for p in files:
 k=p.stem.split('_')[0]
 with Image.open(p) as im:assert list(im.size)==shots[k]['pixels']
for p in D.rglob('*.png'):
 with Image.open(p) as im:im.verify()
links=0
for f in D.rglob('*.md'):
 for url in re.findall(r'\]\(([^)]+)\)',f.read_text()):
  if '://' in url:continue
  p=(f.parent/url.split('#')[0]).resolve()
  assert p.is_relative_to(B.parents[2]) and p.exists(),(f,url)
  links+=1
for f in D.rglob('*.py'):ast.parse(f.read_text())
web=(D/'viewer.html').read_bytes()
for name,r in j('records/web.json').items():
 k=web.index(('id="'+name+'">').encode())+len(name)+6
 buf=base64.b64decode(web[k:web.index(b'</script>',k)],validate=True)
 if r['gz']:buf=gzip.decompress(buf)
 assert len(buf)==r['size'] and hashlib.sha256(buf).hexdigest()==r['sha']
assert 'viewer.html' in (D/'index.html').read_text() and b'index.html' in web
man=D/'records/delivery.sha256';count=0
if man.exists():
 for ln in man.read_text().splitlines():
  expected,p=ln.split('  ',1)
  assert sha(D/p)==expected,p
  count+=1
print('C2-4 OK |',links,'local links |',len(files),'renders | 10 static gaps | 6 rings |',count,'checksummed paths')
