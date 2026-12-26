from pathlib import Path
import re,json,hashlib,os
D=Path(__file__).resolve().parents[1];E=D.parent
read=lambda f:json.loads((D/f).read_text())
def sha(p):
 h=hashlib.sha256()
 with p.open('rb')as stream:
  for buf in iter(lambda:stream.read(4<<20),b''):h.update(buf)
 return h.hexdigest()
meta=read('records/model.json');assert sha(D/'model'/meta['file'])==meta['sha256']
checks={}
for path in [E/'model/Megumin_BaseBody_E03.blend',E/'model/Megumin_BaseBody_E03_Tripo.blend',E/'tripo/E03_P2_tests.fbx']:
 expected={'.fbx':meta['tripo']}.get(path.suffix,read('../records/tripo-model.json')['sha256'] if '_Tripo' in path.name else meta['control_source'])
 assert sha(path)==expected
 checks[path.name]=expected
for l in (E/'records/before.sha256').read_text().splitlines():
 digest,n=l.split('  ',1)
 assert sha(E.parent/n)==digest
 checks[n]=digest
(D/'qa/sources.json').write_text(json.dumps(checks,indent=1))
q=read('qa/results.json');assert q['model']==meta['sha256'] and q['restored'] and q['source']['ok']
for k,v in q['frames'].items():
 assert v['head_neck']['single_loop'] and v['head_shirt']['contacts']==0
 if 'SI'in v:
  a=read('qa/full-'+k+'.json')
  assert a['ok'] and a['vertex_sha256']==v['sig'] and v['SI']==0 and not v['shirt']['contacts'] and not v['shorts']['contacts']
 for n,d in v.items():
  if n.startswith('shoe'):assert not d['contacts']
assert len(q['frames'])==12
if (D/'index.html').exists():
 imgs={r['path']:r for r in map(json.loads,(D/'records/frames.jsonl').read_text().splitlines())}
 for path in (D/'review').glob('*.png'):
  r=imgs['review/'+path.name]
  assert sha(path)==r['sha256'] and r['source_sha256']in (meta['sha256'],checks['Megumin_BaseBody_E03_Tripo.blend'])
 for file in ['index.html','report.html']:
  for link in re.findall(r'(?:href|src)="([^"#]+)',(D/file).read_text()):
   if '://' not in link: assert (D/link).exists(),link
 assert read('qa/chrome.json')['ok']
print('source files',len(checks),'pose checks',len(q['frames']),'full studies',sum('SI'in v for v in q['frames'].values()))
files=[p for p in D.rglob('*') if p.is_file()and 'work' not in p.relative_to(D).parts and not p.name.startswith('.') and p.name!='SHA256SUMS' and '__pycache__'not in p.parts]
(D/'records/SHA256SUMS').write_text(''.join(sha(f)+'  '+str(f.relative_to(D))+'\n' for f in sorted(files)))
