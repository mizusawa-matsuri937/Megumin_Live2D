"""Read-only validation for C2-3b, no network calls."""
from pathlib import Path
import ast,base64,hashlib,json,re
from PIL import Image
from shape import D,SRC,DST,sha,gl,field,np,apply
def read(x):return json.loads((D/x).read_text())
for rel,h in read('records/sources.json').items():
 assert sha(D.parents[3]/rel)==h
s=read('records/shape.json')
assert sha(SRC)==s['input_sha256']
assert sha(DST)==s['output_sha256']==read('qa/ref/measurements_s.json')['model_sha']
assert sha(D/'records/field.f64')==s['field_sha256']
a=read('qa/mesh/H02-S.json')
assert a['sha256']==s['output_sha256'] and all(a['invariants'].values())
assert a['intersections']['abnormal_pairs']==a['orientation']['zero_area']==a['orientation']['rotated_at_least_90']==0
assert all(x['max_field_jump']==0 for x in read('qa/mesh/H02-S_boundaries_22eb46617d.json')['boundaries'])
_,_,v=gl(SRC);_,_,u=gl(DST)
f=field();assert f.astype('<f8').tobytes()==(D/'records/field.f64').read_bytes()
p,n=v(0),v(1)
apply(p,n,f)
for i,x in enumerate((p,n,v(2),v(3))):assert np.array_equal(x,u(i)),i
for i,k in enumerate(('position','normal')):assert hashlib.sha256(u(i)).hexdigest()==s[k+'_sha256']
page=(D/'index.html').read_bytes()
for key,p in [('asset',D.parent/'stageC2-3/raw/H02_Right_Hand.glb'),('field',D/'records/field.f64')]:
 assert base64.b64decode(page.split(('id="'+key+'" type="text/plain">').encode())[1].split(b'</script>')[0],validate=True)==p.read_bytes()
for k in ('position_sha256','normal_sha256'):assert s[k].encode() in page
cams=read('records/cameras.json')
assert len(cams)==16
for tag in ('H02','H02-S'):
 r=read('records/'+tag+'_blender.json')
 assert r['triangles']==4915652 and r['vertices']==2486880 and len(r['maps'])==3
 assert r['render_center']==read('../stageC2-3/records/blender.json')['center_BU']
 for name in cams:
  for m in ('pbr','clay'):
   path=D/'review/renders'/f'{tag}_{name}_{m}.png'
   if tag=='H02' and name not in ('hand','reverse'):path=D.parent/'stageC2-3/review/renders'/f'{name}_{m}.png'
   with Image.open(path) as img:img.verify()
files=[p for p in D.rglob('*') if p.is_file()]
for p in files:
 if p.suffix=='.png':
  with Image.open(p) as im:im.verify()
 if p.suffix=='.md':
  for rel in re.findall(r'\]\(([^)]+)\)',p.read_text()):
   assert (p.parent/rel).exists(),rel
 if p.suffix=='.py':ast.parse(p.read_text())
assert sum(p.suffix=='.glb' for p in files)==1
manifest=D/'records/delivery.sha256'
if manifest.exists():
 for line in manifest.read_text().splitlines():
  h,rel=line.split('  ',1)
  assert sha(D/rel)==h,rel
print('Verified H02-S',s['output_sha256'],'16 views x 2 versions x 2 modes, GLB XYZ, normals, indices, UVs, sources, links, and embedded data.')

