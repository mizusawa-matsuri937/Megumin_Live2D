"""Audit local references, camera registration, source fingerprint and delivery payload."""
from pathlib import Path
from collections import Counter
import hashlib,json,re,sys
from PIL import Image
E=Path(__file__).resolve().parents[1]
A=E.parents[1]/'assembly03'
def load(p):return json.loads((E/p).read_text())
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def check(final):
 calcs={};media={};tags={};refs=0
 s=(E/'records/gallery.js').read_text().strip()
 g=json.loads(s.removeprefix('window.E01=').removesuffix(';'))
 specs=load('records/shots.json');raw={v['path']:v for v in map(json.loads,(E/'records/render.jsonl').read_text().splitlines())}
 baseline=json.loads((A/'records/shots.json').read_text());ais={v['id']:v for v in baseline}
 aa={v['path']:v for v in map(json.loads,(A/'records/render.jsonl').read_text().splitlines())}
 model=load('records/model.json');reopened=load('qa/reopened.json')
 assert model['sha256']==reopened['sha256']==sha(E/'model'/model['file'])
 assert reopened['pass'] and len(reopened['visible_geometry'])==23
 src=A/'model/Megumin_School_A03.blend'
 assert src.stat().st_size==698649054
 master=sha(src);assert master=='847f9dca1d778e996bd9830e0846cf29b3a6fc3172f58bc143e1e6dca854c439'
 def lookup(url):
  p=(E/url).resolve()
  assert not any(k in p.parts for k in ['stage0','stage1','stage1e','stage1f','head-reference-pack'])
  assert p.is_relative_to(E) or p.is_relative_to(A) or p.is_relative_to(E.parents[3]/'Megumin_3D_Reference/00_live2d_originals')
  if url not in media:
   with Image.open(p) as im:
    assert im.width>0 and im.height>0
    md=dict(wh=im.size,sha256=sha(p),bytes=p.stat().st_size)
    im.verify()
   media[url]=md
   if p.is_relative_to(A):assert md['sha256']==aa[p.relative_to(A).as_posix()]['sha256']
   if url.startswith('review/'):assert md['sha256']==raw[url]['sha256'] and model['sha256']==raw[url]['model_sha256']
  return media[url]['wh']
 def lookup_camera(url):
  if url.startswith('qa/objects_'):return specs[Path(url).stem.removeprefix('objects_')]
  if 'assembly03/'in url:return ais[Path(url).stem]
  if url.startswith('review/'):return specs[Path(url).stem]
 def match(a,b):
  if not a or not b:return False
  if abs(a['scale']-b['scale'])>1e-7:return False
  return all(abs(i-j)<1e-6 for rowa,rowb in zip(a['m'],b['m']) for i,j in zip(rowa,rowb))
 for entry in g['shots']:
  key=entry['id'];assert key not in tags
  props=['color','clay','compare','compareClay','thumb'];paths=[entry[k]for k in props if k in entry]
  tags[key]=paths
  for p in paths:lookup(p)
  if 'clay'in entry:assert lookup(entry['clay'])==lookup(entry['color'])
  if entry.get('compare')and entry.get('aligned',True):
   a,b=entry['color'],entry['compare'];l,h=lookup(a);w,d=lookup(b)
   assert l*d==h*w and a!=b and match(lookup_camera(a),lookup_camera(b)),entry
   calcs[key]=[l,w]
 assert len({s['angle']%360 for s in g['shots'] if 'angle'in s})==24
 if final:
  assert len(raw)==g['total']==g['ready']==146
  assert set(raw)=={u for u in media if u.startswith('review/')}
  assert load('qa/gallery_proof.json')['full_pass']
 docs=[*E.rglob('*.md'),E/'index.html',E/'report.html',E/'qa/resources.html']
 missing=[]
 for p in docs:
  for a,b in re.findall(r'\]\(([^)]+)\)|(?:href|src)="([^"]+)"',p.read_text()):
   rawurl=a+b;url,_,target=rawurl.partition('#')
   if ':' in url or not url:continue
   f=(p.parent/url).resolve()
   assert not any(k in f.parts for k in ['stage0','stage1','stage1e','stage1f','head-reference-pack'])
   if not (f.is_file() or (url.endswith('/') and f.is_dir())) or f==E/'index.html' and target and target.split('/')[0]not in tags:missing.append([str(p.relative_to(E)),rawurl])
   refs+=1
 if final:assert not missing,missing
 report=dict(final=final,source=master,bytes=src.stat().st_size,model=model,view_count=len(tags),resources=len(media),comparisons=len(calcs),anchors_and_links=refs,missing_links=missing,group_counts=Counter(x['group']for x in g['shots']),aligned=calcs,media=media)
 (E/('qa/package.json' if final else 'work/package.json')).write_text(json.dumps(report,indent=1,ensure_ascii=False)+'\n')
 print({k:v for k,v in report.items() if k not in ['media','aligned']})
if __name__=='__main__':check('--partial'not in sys.argv)
