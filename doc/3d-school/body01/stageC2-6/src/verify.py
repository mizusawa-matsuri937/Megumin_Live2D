"""Offline checks of the approved body, turnarounds, lighting parity and intact delivery."""
from pathlib import Path
from PIL import Image
import hashlib, json, re, sys, os
import numpy as np
D=Path(__file__).resolve().parents[1]
R=D/'records';B=D.parent
def load(p):return json.loads(p.read_text())
def sha(p):
 with open(p,'rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def manifest():
 files=[p for p in sorted(D.rglob('*')) if p.is_file() and not (p.name.startswith('.') or p.name=='delivery.sha256' or '__pycache__' in p.parts or 'custom' in p.parts)]
 return ''.join(sha(p)+'  '+p.relative_to(D).as_posix()+'\n' for p in files)
def geometry():
 a=load(R/'reopened.json');z=load(R/'C25C_source.json')
 assert sha(D/'model/Megumin_School_C26.blend')==a['sha256']
 assert sha(B/'stageC2-5c/model/Megumin_School_C25C.blend')==a['source_sha256']==load(B/'stageC2-5c/records/reopened.json')['sha256']
 assert sha(B/'stageC/raw/Megumin_School_Body_C01.glb')=='053306479a8e3aca90261f220e467b7f98874689f131d88b66f496e6156722a9'
 assert sha(B/'stageC/compatible/C01_blender.glb')=='6c7467e69b9d4dfa1a3d3dd5a92c3c8d57d93d5d6894d2f7e169d38884bd864b'
 assert a['unchanged'] and a['body_signature']==hashlib.sha256(json.dumps(z,sort_keys=True).encode()).hexdigest()
 assert len(z['objects'])==a['mesh_objects']==22 and len(z['packed'])==6 and len(z['lights'])==4
 assert sum(z['meshes'][m]['faces'] for m,_ in z['objects'].values())==a['instance_triangles']==20124870
 obj=load(D/'qa/objects.json')['objects']
 for x in obj:
  assert [x['data'],x['matrix']]==z['objects'][x['name']]
  assert z['meshes'][x['data']]['positions']==x['local_pos_sha256']
  assert z['meshes'][x['data']]['triangles']==x['faces_sha256']
 old=load(B/'stageC/records/geometry.json')['blender']
 lo=np.min([x['minimum'] for x in obj],axis=0)
 hi=np.max([x['maximum'] for x in obj],axis=0)
 assert np.array_equal(lo,old['min_BU']) and np.array_equal(hi[1:],old['max_BU'][1:])
 assert [x['name'] for x in obj if x['maximum'][0]==hi[0]]==['C25  |  圆扣']
 print('Body data and bounds verified. C01, C25C extents in BU',old['dimensions_BU'],(hi-lo).tolist())
def reviews():
 cams=load(R/'cameras.json');keys=load(R/'shots.json')
 assert len(keys)==len(cams)==30
 arrays={}
 limits=[]
 for version in ('C25C','C01'):
  r={}
  for ix in range(1,5):
   m=load(R/f'{version}_{ix}.json')
   assert len(m)==(10 if ix%2 else 20)
   r.update(m)
  assert len(r)==60
  arrays[version]=r
 all_sha=set()
 for i,(k,label) in enumerate(keys,1):
  c=cams[k]
  assert c['frame']==i and c['label']==label
  rg=[]
  for style in ('color','clay'):
   img=k+'.png';uid=style+'/'+k
   p=arrays['C25C'][uid];q=arrays['C01'][uid]
   assert p['frame']==q['frame']==i and p['rig']==q['rig'],uid
   g=p['rig'];assert len(g['lights'])==4 and g['camera']==c['object'] and g['ortho']==c['ortho'] and g['size']==c['px']+[100]
   assert g['management']==['sRGB','Standard','None',1.0,0.0] and g['render'][:3]==['CYCLES','CPU',16]
   assert np.array_equal(np.array(g['xf'])[:3,3],c['position'])
   assert bool(g['override'])==(style=='clay')
   rg.append({n:e for n,e in g.items() if n not in ('override','scene')})
   for v,item in [('C25C',p),('C01',q)]:
    f=D/'review'/v/style/img
    assert sha(f)==item['sha256'];all_sha.add(item['sha256'])
    with Image.open(f) as im:
     assert list(im.size)==c['px'] and im.mode=='RGB'
     a=np.asarray(im)
     if i<=10:
      # Check the projected silhouette is surrounded by the light studio background.
      mask=a[:,:,1]<205
      y,x=np.where(mask)
      pad=[int(x.min()),int(im.width-1-x.max()),int(y.min()),int(im.height-1-y.max())]
      assert min(pad)>20 and np.ptp(y)>.76*im.height
      limits.append(min(pad))
     assert a[:,:,1].std()>6,(v,uid)
  assert rg[0]==rg[1]
 assert len(all_sha)==120
 print('120 PNGs verified. 60 matched pairs, 30 cameras. Minimum full-view dark silhouette margin',min(limits),'px')
def complete():
 closer=load(R/'closer.json')
 for side in ('right','left'):
  for surface in ('color','clay'):
   file=D/'review/closer'/f'{side}_{surface}.png'
   assert sha(file)==closer[side][surface] and Image.open(file).size==(880,864)
 assert len(list((D/'art').glob('*.png')))>=6
 fil=(D/'index.html').read_text()
 assert all(k in fil for k,_ in load(R/'shots.json'))
 for page in D.rglob('*.md'):
  for url in re.findall(r'\]\(([^)]+)\)',page.read_text()):
   if url.startswith(('https:','http:','#')):continue
   assert (page.parent/url.split('#')[0]).exists(),(page,url)
 print('Spot views, gallery, plates and documentation links checked.')
if __name__=='__main__':
 geometry()
 if '--geometry' not in sys.argv:
  reviews()
  if '--renders' not in sys.argv:
   f=R/'delivery.sha256'
   if '--record' in sys.argv:
    assert not f.exists()
    f.write_text(manifest())
   complete()
   for line in f.read_text().splitlines():
    h,name=line.split('  ',1)
    assert sha(D/name)==h,name
   print('Delivery SHA256 OK',len(f.read_text().splitlines()))
