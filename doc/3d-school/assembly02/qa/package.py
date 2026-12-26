"""After Chrome tests, verify source fingerprints, audit documents, and checksum the entire delivery."""
from pathlib import Path
from urllib.parse import urlsplit,unquote
import numpy as np
import json,hashlib,re
A=Path(__file__).resolve().parents[1]
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def load(p):return json.loads((A/p).read_text())
def main():
 q=load('qa/verification.json');g=load('qa/gallery_report.json')['summary'];c=load('qa/chrome.json')
 m=sha(A/'model/Megumin_School_A02.blend')
 assert m==load('records/reopened.json')['sha256']==g['model_sha256']==q['evidence']['model']['sha256']
 assert q['pass_all'] and c['passed'] and g['passed']
 replay=load('qa/guide_replay.json')
 assert replay['passed'] and replay['model_sha256']==m
 assert sum(replay[k]['vertices'] for k in 'RL')==289422
 for path,digest in replay['files'].items():assert sha(A/path)==digest
 assert c['fullscreen']['element']=='app' and not c['errors'] and not c['assets']['failed'] and not c['routeTest']['failures']
 assert g['checks']>=4500 and g['cameras_checked']==95 and g['render_count']==190 and c['assets']['count']==g['decoded_assets']
 assert c['routeTest']['total']>=245 and g['gallery_count']==g['thumbs']
 assert all((A/'model'/n).is_file() for n in ['Megumin_School_A02.blend'])
 h=load('records/clear.json');assert h['model_sha256']==m and len(h['images'])==2
 for name,info in h['images'].items():assert sha(A/'art'/name)==info['sha256']
 original=sha(A.parent/'assembly01/model/Megumin_School_A01.blend')
 assert original==load('records/base_assembly.json')['sha256']
 checks={}
 for row in (A/'records/source.sha256').read_text().splitlines():
  hexstr,path=row.split('  ',1)
  expected=hexstr
  active=sha(A.parents[2]/path)
  actual=sha(A/'recovery/Megumin_School_C26B.blend') if path.endswith('_C26B.blend') else active
  checks[path]=dict(approved=expected,observed=active,build_input=actual)
  assert actual==expected
 assert len(checks)==6
 links=[]
 for p in A.rglob('*.md'):
  if p.is_relative_to(A/'work'):continue
  for uri in re.findall(r'\]\(([^)]*)\)',p.read_text()):
   u=urlsplit(uri)
   if u.scheme or not u.path:continue
   ref=(p.parent/unquote(u.path)).resolve()
   assert not set(ref.parts).intersection({'stage0','stage1','stage1e','stage1f','head-reference-pack'})
   links.append((p,ref))
 data={'identity':'A02','status':'pending human review','model_sha256':m,'base_model_sha256':original,
       'input_integrity':checks,'cameras':95,'renders':190,'diagnostic_renders':2,'old_camera_replays':4,
       'gallery_items':g['gallery_count'],'image_checks':g['checks'],'engineering_checks':q['passed'],
       'image_notes':g['notes'],'chrome':c['version'],'chrome_tests':len(c['tests']),'image_assets':c['assets']['count'],
       'verified_states':c['routeTest']['total'],'links':len(links)}
 (A/'records/delivery.json').write_text(json.dumps(data,indent=2,ensure_ascii=False)+'\n')
 for s,r in links:assert r.exists(),(s,r)
 dest=A/'records/delivery.sha256'
 paths=sorted(p for p in A.rglob('*') if p.is_file() and p!=dest and p.name!='.DS_Store' and not {'work','__pycache__'}.intersection(p.relative_to(A).parts))
 dest.write_text(''.join(sha(p)+'  '+str(p.relative_to(A))+'\n' for p in paths))
 print('files',len(paths),'logical bytes',sum(p.stat().st_size for p in paths))
 print({k:v for k,v in data.items() if k!='input_integrity'})
if __name__=='__main__':main()
