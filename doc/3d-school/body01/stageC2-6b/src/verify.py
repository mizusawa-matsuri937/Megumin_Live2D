"""Read-only final inspection except the explicit first-time --record switch."""
from pathlib import Path
from PIL import Image
import numpy as np
import hashlib,sys,re,json
D=Path(__file__).resolve().parents[1];R=D/'records';C=D.parent/'stageC2-6'
def get(p):return json.loads(p.read_text())
def sha(path):
 with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def rendered(path,px,sign=None):
 assert path.is_file(),path
 h=sha(path)
 if sign:assert h==sign,path
 with Image.open(path) as im:
  assert list(im.size)==px and im.mode=='RGB',path
  a=np.asarray(im)
  assert a[:,:,1].std()>4.,path
  assert not np.any((a[:,:,0]>245)&(a[:,:,1]<8)&(a[:,:,2]>245)),path
  if px==[1120,2000]:
   y,x=np.where(a[:,:,1]<205)
   assert min(y.min(),x.min(),px[0]-1-x.max(),px[1]-1-y.max())>20
   assert np.ptp(y)>1520
 return h
def check():
 z=get(R/'assembly.json');p=get(R/'reopened.json')
 assert z['src']==sha(C/'model/Megumin_School_C26.blend')==p['source']
 assert z['sha256']==p['sha256']==sha(D/'model'/p['project'])
 assert p['meshes']==23 and p['triangles']==20234342 and len(p['textures'])==6
 assert p['all_source_uvs_unchanged'] and p['all_c26b_material_assignments_verified']
 assert p['host_sole_xyz']==z['body']['xyz']
 for key,part in [('cuff','cuff/patch.npz'),('trim','cuff/trim.npz'),('wrap','wrap/'+z['wrap_file']),('clasp','clasp/bridge.npz'),('sole','soles/patch.npz'),('normal_patch','soles/normals.npz')]:
  assert sha(D/part)==z[key],part
 old=get(C/'records/C25C_source.json')
 assert old['packed']==p['textures']
 print('Blender project, 6 packed images, 6 production inputs verified.')
def images():
 cams=get(C/'records/cameras.json');closer=get(C/'records/closer.json')
 marks=set();rigs={};hue=0
 for i in range(1,5):
  style='color' if i<=2 else 'clay'
  a=get(R/f'C26B_{i}.json');b=get(C/f'records/C25C_{i}.json')
  assert len(a)==(12 if i%2 else 20) and set(b).issubset(a)
  for key,item in a.items():
   g=item['rig'];k=key.split('/')[1]
   if key.startswith('closer/'):
    side=k.split('_')[0];meta=closer[side];px=[880,864]
    assert meta['matrix']==g['xf'] and meta['ortho']==g['ortho']
    expected=b[style+'/'+('r90' if side=='right' else 'l90')]['rig']
    for j in ('lights','management','world','render','override'):assert g[j]==expected[j]
    prior=C/'review'/(key+'.png');sign=meta[style];k=side
   else:
    prior=C/'review/C25C'/(key+'.png');sign=b[key]['sha256']
    px=cams[k]['px'];old=b[key]['rig'];old['scene']=g['scene']
    assert old==g and item['frame']==b[key]['frame']==cams[k]['frame']
   assert item['frame'] in range(1,31)
   assert bool(g['override'])==(style=='clay') and g['size']==px+[100]
   base={j:t for j,t in g.items() if j not in ('scene','override')}
   if k in rigs:assert rigs[k]==base
   rigs[k]=base
   rendered(prior,px,sign)
   h=rendered(D/'review'/(key+'.png'),px,item['sha256']);marks.add(h)
   if style=='color':assert sign!=h;hue+=1
 assert len(marks)==64 and len(rigs)==hue==32
 print('Verified 64 renders, 64 originals, 32 matched views.')
def validate_links():
 for path in D.rglob('*.md'):
  for p in re.findall(r'\]\(([^)]+)\)',path.read_text()):
   if p.startswith(('http:','https:','#')):continue
   assert (path.parent/p.split('#')[0]).exists(),(path,p)
 html=(D/'index.html').read_text()
 assert 'Megumin_School_C26B.blend' in html and 'claspR' in html and 'claspL' in html
 assert all(shot in html for shot,_ in get(C/'records/shots.json'))
 assert all((D/h).exists() for h in re.findall(r'href="([^"#][^"]*)"',html) if not h.startswith(('http','data:')))
 for k in ('01_overview','02_detail','03_fix'):
  with Image.open(D/'art'/(k+'.png')) as pic:pic.verify()
 print('Verified linked notes and plates.')
def sources():
 return sorted(p for p in D.rglob('*') if p.is_file() and not p.name.startswith('.') and not set(('__pycache__','custom')).intersection(p.parts) and p.name!='delivery.sha256')
if __name__=='__main__':
 check()
 if '--body' not in sys.argv:
  images()
  if '--review' not in sys.argv:
   dest=R/'delivery.sha256'
   if '--record' in sys.argv:
    assert not dest.exists()
    dest.write_text(''.join(sha(p)+'  '+p.relative_to(D).as_posix()+'\n' for p in sources()))
   validate_links()
   for s in dest.read_text().splitlines():
    h,fn=s.split('  ',1);assert sha(D/fn)==h,fn
   print('Verified manifest',len(dest.read_text().splitlines()))

