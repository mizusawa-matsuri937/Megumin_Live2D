"""Verify the four proposed inputs. No network, image editing or job submission."""
from pathlib import Path
from PIL import Image
import hashlib,json,shutil,re
import numpy as np
D=Path(__file__).resolve().parents[1]
J=lambda p:json.loads(p.read_text())
def digest(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def check(p):
 with Image.open(p) as im:
  im.verify()
  assert im.format=='PNG'
  return list(im.size)
source_input=(D.parent/'records/source.sha256').read_text().strip().splitlines()
assert len(source_input)==17
for row in source_input:
 h,f=row.split('  ',1)
 assert digest(D.parents[3]/f)==h
assert digest(D.parent/'study/D02_Scale_AB.blend')==J(D.parent/'records/delivery.json')['study']
chosen=J(D/'records/selected.json')
archive=D/'candidate';archive.mkdir(exist_ok=True)
profile={'family':'hd','model_version':'v3.5-20261108','geometry_quality':'detailed','face_limit':5000000,'quad':False,'texture':True,'texture_quality':'detailed','texture_mode':'traditional','pbr':True,'delight':True,'generate_parts':False}
schema=J(D.parent/'records/mcp_tools.json')['tripo_multiview_to_model']['inputSchema']
assert set(profile).issubset(set(schema['properties']))
for k,v in profile.items():
 declaration=schema['properties'][k]
 assert type(v)==dict(integer=int,string=str,boolean=bool)[declaration['type']]
 if 'enum' in declaration:assert v in declaration['enum']
report={'stage':'B','submitted':False,'status':'awaiting image and parameter approval','estimated_credits':70,'settings_proposed':profile,'angle_convention':'Anatomical sides. Verify the upload slots against the provider view indicators before submission.','views':{}}
for slot,angle,desc in [('front','front','right leg white wraps at viewer left'),('right','m90','character right side, facing viewer right'),('back','back','back with palms visible'),('left','p90','character left side, facing viewer left')]:
 src=D/chosen[angle]
 dst=archive/(slot+'.png')
 if not dst.exists():shutil.copyfile(src,dst)
 assert digest(src)==digest(dst)
 assert dst.stat().st_size<20*1024**2
 w,h=check(dst)
 assert w==938 and h in (1676,1677)
 report['views'][slot]=dict(source=chosen[angle],file=str(dst.relative_to(D)),description=desc,sha256=digest(dst),pixels=[w,h],size_bytes=dst.stat().st_size)
assert len(set(r['sha256'] for r in report['views'].values()))==4
assert len(list(archive.iterdir()))==4
(D/'records/tripo_proposal.json').write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n')
views=sorted((D/'review').glob('*.png'))
assert len(views)==12
manifest={}
for p in views:
 manifest[p.name]=dict(size=check(p),sha256=digest(p))
for k,path in chosen.items():
 im=D/'guide'/(k+'_D02_depth.png')
 assert check(im)==[1540,2750]
 layer=np.array(Image.open(im).getchannel('A'))
 start,end=np.where(layer>200)[0][[0,-1]]
 assert abs(start-135)<3
 if k=='back':assert end<695
 elif k=='front':assert end>820
 print(k,check(D/path),int(start),int(end))
impaths=sorted([p for folder in ('front','details','views') for p in (D/folder).rglob('*.png')])
prompts=sorted([p for folder in ('front','details','views') for p in (D/folder).rglob('*.txt')])
assert len(impaths)==len(prompts)
for p in impaths:check(p)
for src in D.rglob('*.md'):
 for link in re.findall(r'\]\(([^)]+)\)',src.read_text()):
  if '://' not in link:assert (src.parent/link.split('#')[0]).exists(),(src,link)
(D/'records/checks.json').write_text(json.dumps(dict(verified_sources=17,study_unchanged=True,review=manifest,images=[str(s.relative_to(D)) for s in impaths],prompts=[str(s.relative_to(D)) for s in prompts]),indent=2,ensure_ascii=False))
print('PASS',len(impaths),'source images,',len(prompts),'prompt files,',len(views),'review sheets, 4 originals. No upload.')
