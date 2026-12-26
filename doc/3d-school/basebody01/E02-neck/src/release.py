"""Only select N01 when the saved model, audit and full offline viewer all agree."""
from pathlib import Path
import json,hashlib,sys,re,os
from collections import Counter
P=Path(__file__).resolve().parents[1];B=P.parent;I=B/'E02-integrated';R=B/'E02-F01/continuation'
def read(p):return json.loads(p.read_text())
def load(name):return read(P/name)
def save(p,data):
 p.write_text(json.dumps(data,indent=1,ensure_ascii=False,allow_nan=False)+'\n')
def sha(p):
 with p.open('rb')as f:return hashlib.file_digest(f,'sha256').hexdigest()
def validate(folder):
 entries=(folder/'records/SHA256SUMS').read_text().splitlines()
 for ln in entries:
  expected,name=ln.split('  ',1);path=(folder/name).resolve()
  assert path.is_relative_to(folder)and sha(path)==expected,name
 return len(entries)
def frozen():
 old=read(I/'qa/sources.json')
 n=validate(I);assert n==238
 for name,data in old['inputs'].items():
  if 'School_A03' in name:p=B.parent/'assembly03/model'/name
  elif name=='source.glb':p=B/'E02-F01/tripo/source.glb'
  elif name=='F01.png':p=B/'foot-review/F01.png'
  else:p=B/('E01' if 'E01' in name else 'E02')/'model'/name
  assert sha(p)==data['sha256'],name
 for root in [R,R.parent]:
  info=read(root/'records/model.json');assert sha(root/'model'/info['file'])==info['sha256']
 save(P/'qa/sources.json',dict(inputs=old['inputs'],integrated=read(I/'records/model.json'),parent_verified_files=n,F01_R2=read(R/'records/model.json')))
 print('Original E02, E01, A03, both F01, GLB, original art and',n,'integrated records verified')
def links():
 n=0
 for path in [P/'README.md',P/'report.html',P/'index.html',P/'src/README.md',*P.glob('team/*/README.md')]:
  text=re.sub(r'\x60\x60\x60.*?\x60\x60\x60','',path.read_text(),flags=re.S)
  for href in re.findall(r'(?:href|src)="([^"]+)"'if path.suffix=='.html'else r'\]\(([^ )]+)',text):
   if href.startswith(('#','data:','https:','http:')):continue
   f=(path.parent/href.split('#')[0]).resolve()
   if f in (P/'records/delivery.json',P/'records/SHA256SUMS'):continue
   assert f.is_relative_to(B.parent) and f.exists(),(path,href)
   n+=1
 return n
def select():
 m=load('records/model.json');model=P/'model'/m['file'];h=m['sha256'];prev=load('records/parent-selection.json')
 assert h==sha(model) and m['bytes']==model.stat().st_size
 build=load('records/build.json');q=load('qa/reopened.json');surface=load('qa/body.json')
 assert build['input']==prev['sha256']==q['input'] and q['sha256']==h==surface['source_sha256']
 assert q['pass_all']and q['rig']['ok'] and q['footwear'] and q['both_views_identical_surface']
 assert q['neck']['unchanged_elsewhere'] and q['hashes']==build['hashes']
 assert q['neck']['edited']==build['moved_points']==8706
 assert all(a['outside_neck_unchanged']for a in q['keys'].values()) and all(a['unchanged']for a in q['feet'].values())
 assert q['hashes']['xyz']==surface['vertex_sha256'] and q['hashes']['triangles']==surface['face_sha256']
 assert surface['ok']and surface['restored_xyz']==prev['surface_sha256']
 for k in ('all_intersections','nonmanifold_edges','inconsistent_winding_edges','zero_area_faces','boundary_edges'):assert not surface[k]
 assert surface['euler']==2 and surface['face_components']==1
 head=load('qa/hair.json');cloth=load('qa/contacts.json');shoe=load('qa/footwear.json')
 assert head['static_geometry_ok'] and head['skin_seam']['single_loop'] and head['skin_seam']['pairs']==1324
 assert head['ear']['failed_slices']==0 and head['changed_outside_locks']==0
 assert cloth['passed'] and cloth['model']==h and len(cloth['pieces'])==21 and not any(d['contacts']for d in cloth['pieces'].values())
 assert shoe['passed']and shoe['geometry']['ok'] and shoe['switches']['restored']
 profile=load('qa/profile.json');assert profile['verified_readback'] and profile['r120_after']['repeated_outward_BU']==0.
 assert profile['r120_after']['max_one_step_turn_deg']<4 and profile['r120_before']['max_one_step_turn_deg']>13
 table=load('team/06/r120-render-check.json')
 assert max(s['max_abs_px'] for s in table['frames'].values())<1.
 whole=load('qa/whole-images.json');sil=load('qa/silhouette.json')
 assert whole['source']==h and len(whole['frames'])==len(sil['frames'])==48
 assert max(a['other']['p95']for a in sil['frames'].values())<=1
 assert set(k for k,v in sil['frames'].items()if v['other']['over4'])==set(load('qa/edge-review.json'))
 web=load('qa/chrome.json');shots=load('qa/registered.json')
 assert not web['sample'] and not shots['preview'] and web['fullscreen'] and not web['errors'] and not web['images']['fail']
 assert web['html_sha256']==sha(P/'index.html') and shots['model']==h and web['catalog']==shots['items']==104
 assert web['views']==shots['frames']==114 and web['routes']>=185
 assert all(not v['overlap']and not v['overflow']for v in web['layouts'])
 for path,hashcode in shots['urls'].items():assert hashcode==sha(P/path),path
 ledger={a['path']:a for a in map(json.loads,(P/'records/frames.jsonl').read_text().splitlines())}
 assert len(ledger)==114 and len(ledger)==len(list((P/'review').glob('*/*.png')))
 for name,t in ledger.items():
  assert t['engine']=='CYCLES'and t['device']=='GPU' and t['sha256']==shots['urls'][name]
  assert t['source_sha256']==(prev['sha256'] if 'before/' in name else h)
 frames=Counter(t['source_sha256']for t in ledger.values())
 assert frames[h]==98 and frames[prev['sha256']]==16
 assert sha(P/'records/joints.json')==build['joints']
 record={**prev,'folder':P.name,'model':str(model.relative_to(B)),'revision':'N01','sha256':h,
   'surface_sha256':q['hashes']['xyz'],'joints':str((P/'records/joints.json').relative_to(B)),'joints_sha256':build['joints'],
   'gallery':P.name+'/index.html#neck_r120/pair','report':P.name+'/report.html','project_source':I.name,'input_sha256':prev['sha256'],
   'status':'N01 颈部修订。已选用 F01 R2 双足，完整身体待人工验收。'}
 report=dict(model=m,previous=prev,change='后颈局部修形',geometry=profile,body_intersections=surface['all_intersections'],
  ear_failures=head['ear']['failed_slices'],visible_seams=head['skin_seam']['pairs'],render_counts=frames,viewer_entries=web['catalog'],
  browser=web['browser'],comparisons=web['routes'],images=web['images'],links=links(),stage='E02',cost=0)
 save(P/'records/delivery.json',report)
 files={p for folder in ('art','records','src','team','qa','review','model') for p in (P/folder).rglob('*')
  if p.is_file() and not p.name.startswith('.') and '__pycache__' not in p.parts and p.name!='SHA256SUMS'}
 files.update(P/name for name in ('README.md','index.html','report.html'))
 files.update((P/'work').glob('*.npz'));files.discard(P/'work/body.npz')
 files.update((P/'work/tests').glob('*/*.png'))
 assert all(not f.is_symlink() for f in files)
 (P/'records/SHA256SUMS').write_text(''.join(sha(f)+'  '+str(f.relative_to(P))+'\n'for f in sorted(files)))
 assert validate(P)==len(files)
 live=B/'CURRENT.json';assert read(live)in(prev,record),'Current selection has changed, preserving newer user work'
 if read(live)==prev:
  tmp=P/'work/CURRENT.next';save(tmp,record);os.replace(tmp,live)
 sys.path.insert(0,str(I/'src'))
 from current import current
 assert current()==model
 print('ACTIVE',h,len(files),'files',report['links'],'links',frames)
if __name__=='__main__':
 frozen()
 if '--sources' not in sys.argv:select()
