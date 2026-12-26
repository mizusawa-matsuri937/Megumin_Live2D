"""Validate E02 actual production evidence before selecting a new main workflow input."""
from pathlib import Path
from collections import Counter
import json,sys,re,hashlib
from landmarks import B,P,R,read,write
from current import current
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def entries(root):
 lines=(root/'records/SHA256SUMS').read_text().splitlines()
 for line in lines:
  h,name=line.split('  ',1)
  path=(root/name).resolve()
  assert path.is_relative_to(root) and sha(path)==h, name
 return len(lines)
def check_sources():
 origins=read(R/'qa/after.json');rows={}
 for path,rec in origins.items():
  if isinstance(rec,dict) and 'bytes' in rec and path!='R1':
   f=(R.parent/path).resolve()
   assert f.is_relative_to(B.parent)
   assert sha(f)==rec['sha256'] and f.stat().st_size==rec['bytes'],f.name
   rows[f.name]=rec
 check={str(d.relative_to(B)):entries(d)for d in [B/'E02',R.parent,R]}
 assert list(check.values())==[261,530,447]
 write(P/'qa/sources.json',dict(inputs=rows,manifests=check))
 print('FROZEN SOURCES',check)
def doclinks():
 n=0
 for doc in [P/'README.md',P/'src/README.md',P/'records/team.md',*sorted(P.glob('team/*/*.md')),P/'index.html',P/'report.html']:
  text=re.sub(r'\x60\x60\x60.*?\x60\x60\x60','',doc.read_text(),flags=re.S)
  for url in re.findall(r'(?:href|src)="([^"]+)"'if doc.suffix=='.html'else r'\]\(([^ )]+)',text):
   if url.startswith(('#','http','data:')):continue
   root=(doc.parent/url.split('#')[0]).resolve()
   assert root.is_relative_to(B.parent)
   if root not in (B/'CURRENT.json',P/'records/delivery.json',P/'records/SHA256SUMS'):
    assert root.exists(),(doc,url)
   n+=1
 return n
def package():
 data=lambda name:read(P/name)
 model=data('records/model.json');m=P/'model'/model['file'];h=model['sha256']
 assert m.stat().st_size==model['bytes'] and h==sha(m)
 reopened=data('qa/reopened.json');surface=data('qa/body.json');before=read(R/'qa/reopened.json')
 assert reopened['pass_all'] and h==reopened['sha256']==surface['source_sha256'] and reopened['input']==before['sha256']
 assert all(before[k]==reopened[k]for k in ('counts','keys','hashes','uv','fields','corner_indices','nail_channels'))
 assert reopened['both_views_identical_surface'] and list(map(len,reopened['views'].values()))==[4,20]
 assert reopened['rig']['ok'] and reopened['rig']['objects']==dict(marker=106,link=105,proxy=18)
 interfaces=reopened['interfaces'];pr=[v for v in interfaces.values() if 'after_pairs' in v]
 assert len(pr)==4 and all(x['after_pairs']==0 and x['all_points_inside'] for x in pr)
 assert surface['ok'] and surface['all_intersections']==0 and surface['patch_embedding']['ok']
 assert surface['vertex_sha256']==reopened['hashes']['xyz'] and surface['face_sha256']==reopened['hashes']['triangles']
 assert surface['orientation']=='outward' and surface['face_components']==surface['vertex_components']==1
 assert surface['baseline']['folds_over_150_identical'] and surface['dihedral_over_150']==6
 assert all(surface[k]==0 for k in ['zero_area_faces','boundary_edges','nonmanifold_edges','inconsistent_winding_edges'])
 assert data('team/07/readback.json')['integrated']==h and data('qa/hair.json')['static_geometry_ok']
 gear=data('qa/footwear.json')
 assert gear['passed'] and gear['switches']['restored'] and gear['geometry']['ok'] and gear['static_tests']==72
 assert all(gear['geometry'][s]['visibility']['seen_with_shoe']==0 for s in 'LR')
 clothes=data('qa/contacts.json');assert clothes['passed'] and clothes['model']==h and len(clothes['pieces'])==21
 assert all(d['contacts']==0 for d in clothes['pieces'].values())
 gestures=data('qa/gestures.json');assert gestures['passed'] and gestures['model']==h
 assert set(gestures['checks'])=={'Basis','half','rod'} and not any(m['contacts']for z in gestures['checks'].values()for m in z.values())
 sil=data('team/06/silhouette.json')
 assert sil['complete'] and sil['target_records_verified'] and sil['recorded_model_sha256']==h
 assert all(sil['summary'][f'{mode}_{ref}_upper']['over4']==0 for ref in ['E02','E01']for mode in ['bare','shoe'])
 web=data('qa/chrome.json');reg=data('qa/registered.json')
 assert not web['sample'] and not reg['preview'] and web['html_sha256']==sha(P/'index.html')
 assert not web['errors'] and web['fullscreen'] and web['routes']==168 and not web['images']['fail']
 assert all(not k['overflow']and not k['overlap']for k in web['layouts'])
 assert web['catalog']==reg['items']==94 and web['views']==reg['frames']==92 and reg['model']==h
 for path,expected in reg['urls'].items():assert sha(P/path)==expected,path
 assert len(reg['urls'])==224 and len(list((P/'art/thumb').rglob('*.jpg')))==63
 frames=list(map(json.loads,(P/'records/frames.jsonl').read_text().splitlines()))
 assert len(frames)==len({d['path']for d in frames})==92
 assert all(d['source_sha256']==h and d['engine']=='CYCLES'and d['device']=='GPU'and d['sha256']==reg['urls'][d['path']]for d in frames)
 counts=Counter(d['path'].split('/')[1]for d in frames)
 assert counts==dict(bare=36,shoe=28,clay_bare=18,clay_shoe=10),counts
 assert data('qa/sources.json')['manifests']['E02']==261
 record=dict(stage='E02',status='双足已选用，完整身体待人工验收',folder=P.name,
  model=str(m.relative_to(B)),sha256=h,body='E02 | K · 连续静态母体',surface_sha256=reopened['hashes']['xyz'],
  joints=str((P/'records/joints.json').relative_to(B)),joints_sha256=sha(P/'records/joints.json'),
  gallery=P.name+'/index.html#front/pair',report=P.name+'/report.html',
  project_source='E02-F01/continuation',accepted_feet='F01 R2',input_sha256=before['sha256'],
  proportion='E01 K',cost_this_integration=0,animated=False,rigged=False)
 selection=B/'CURRENT.json'
 if selection.exists():assert read(selection)==record,'A different release is active. Do not overwrite.'
 evidence=dict(model=model,input=before['sha256'],status=record['status'],surface=reopened['hashes'],views=list(reopened['views']),
  calibrated_points=list(data('records/joints.json')['calibration']['changes']),proxy_changes=data('records/build.json')['proxy_edits'],
  geometry=dict(vertices=surface['vertices'],triangles=surface['faces'],intersections=surface['all_intersections'],
   boundary=surface['boundary_edges'],warnings=surface['warnings'],inherited_sharp_edges=surface['dihedral_over_150']),
  contact_tests=21,shoe_tests=72,gestures=list(gestures['checks']),render_groups=counts,
  chrome=web['browser'],routes=web['routes'],images=web['images'],links=doclinks(),
  status_note='静态检查覆盖身体和现有服装接口。未做绑定、受力、行走和整套校服复穿。')
 write(P/'records/delivery.json',evidence)
 files={p for folder in ['src','art','records','qa','team','model','review'] for p in (P/folder).rglob('*')
        if p.is_file() and not p.name.startswith('.') and '__pycache__' not in p.parts and p.name!='SHA256SUMS'}
 files.update(P/name for name in ['index.html','report.html','README.md','work/calfL.npz','work/calfR.npz','work/proxies.npz'])
 assert not any(p.is_symlink()for p in files)
 (P/'records/SHA256SUMS').write_text(''.join(sha(p)+'  '+str(p.relative_to(P))+'\n'for p in sorted(files)))
 assert entries(P)==len(files)
 if not selection.exists():
  with selection.open('x') as f:json.dump(record,f,indent=1,ensure_ascii=False);f.write('\n')
 assert current()==m
 print('E02 ACTIVE',len(files),'verified files',evidence['links'],'links',counts)
if __name__=='__main__':
 check_sources()
 if '--sources' not in sys.argv:package()
