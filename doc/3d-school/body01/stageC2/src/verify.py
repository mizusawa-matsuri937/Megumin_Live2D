"""Validate stage C2-1 evidence and its read-only dependencies. No service calls."""
import ast, hashlib, json, re, subprocess, sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote
from PIL import Image
D=Path(__file__).resolve().parents[1]
B=D.parent
C=B/'stageC'
R=B.parents[2]
def load(p): return json.loads((D/p).read_text())
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def manifest(dir,path):
 names=[]
 for line in path.read_text().splitlines():
  h,k=line.split(None,1)
  f=(dir/k.strip()).resolve()
  assert f.is_relative_to(B) or f.is_relative_to(R/'doc/3d-school/stage1g/blender_d02') or f==R/'doc/3d-school/stage1g/refined/04/front.png' or f.is_relative_to(R/'Megumin_3D_Reference/00_live2d_originals')
  assert f.is_file() and sha(f)==h, f
  names.append(f)
 return len(names)
refs=[]
def add(p,url):
 if not url or url.startswith(('#','https://')):return
 u=unquote(url.split('#')[0]);x=(p.parent/u).resolve()
 assert x.is_relative_to(R) and not re.search('/stage(?:0|1|1e|1f)/',str(x)),url
 assert x.exists(),(p,url)
 refs.append(x)
class Parse(HTMLParser):
 def handle_starttag(self,t,attrs):
  for k,s in attrs:
   if k in ['src','href','xlink:href']:add(self.p,s)
for p in D.rglob('*'):
 if not p.is_file():continue
 if p.suffix=='.html':
  parser=Parse();parser.p=p;parser.feed(p.read_text());parser.close()
 elif p.suffix=='.md':
  for url in re.findall(r'\]\(([^)]+)\)',p.read_text()):add(p,url)
 elif p.suffix=='.json':json.loads(p.read_text())
 elif p.suffix=='.py':ast.parse(p.read_text())
 elif p.suffix.lower() in ['.glb','.blend','.fbx','.obj']:raise AssertionError('Unexpected duplicate high-poly asset')
imgs=list(D.rglob('*.png'))
for p in imgs:
 with Image.open(p) as im:im.verify()
subprocess.run(['node','--check','src/review.js'],cwd=D,check=True)
source=(D/'src/review.js').read_text()
items,plates=[ast.literal_eval(source.split('const '+name+'=')[1].split(';')[0]) for name in ('items','plates')]
assert len(items)==14 and len(plates)==15
for k,title,*other in items:
 original=D/'render'/(k+'_pbr.png')
 if not original.is_file():original=C/'review/C01'/(k+'.png')
 assert original.is_file()
 f=other[-2] if other[-1] in ('wire','d02light') else other[-1]
 add(D/'index.html',f)
 for mode in ['clay']+([other[-1]] if other[-1] in ('wire','d02light') else []):
  comp=D/'render'/(k+'_'+mode+'.png')
  with Image.open(original) as a,Image.open(comp) as b:assert a.size==b.size,(k,mode)
for k,_ in plates:add(D/'index.html',k+'.png')
bl=load('records/blender.json');diag=load('geometry/connectivity.json');hand=load('hands/metrics.json')
assert bl['triangles']==diag['raw_indices']['faces']==4984276
assert diag['nonflat_exact_xyz']['components']==2 and diag['zero_area']==202
assert load('geometry/intersections.json')['cases']['noncoplanar_interior_crossing']['num_pairs']==9
asset=load('service/original.json');a,b=asset['calls']
assert a['result']['model_ids']==[b['identity']] and b['result']['source_task_id']==a['identity']
assert b['result']['parts_known']==False and b['result']['part_names']==[]
assert len(load('service/tools.json'))==40
budget=load('service/budget.json')
assert budget['spent']==0 and budget['authorized_total_ceiling']==budget['remaining_of_authorization']==700 and not budget['orders']
assert load('material/d02_graph.json')['scene'].strip().startswith('D02')
assert len(load('records/d02_lighting.json')['active_meshes'])==1
for side in ('right','left'):
 assert len(hand[side]['fingers'])==5
 assert load('records/wrist_sweep.json')[side]['rest_intersecting_triangle_pairs']==0
for k,v in bl['views'].items():
 for mode in v['modes']:
  with Image.open(D/'render'/(k+'_'+mode+'.png')) as im: assert list(im.size)==v['resolution']
assert len(list((D/'render').glob('*.png')))==32
counts={'locked_originals':manifest(R,B/'records/source.sha256'),'stageC':manifest(C,C/'records/delivery.sha256'),'local_links':len(refs),'image_files':len(imgs),'compared_views':len(items),'linked_plates':len(plates),'new_blender_stills':32,'new_mesh_copies':0}
assert counts['locked_originals']==17 and counts['stageC']==58
print(json.dumps(counts))
if (D/'records/delivery.sha256').exists():print('Verified C2-1 files',manifest(D,D/'records/delivery.sha256'))

