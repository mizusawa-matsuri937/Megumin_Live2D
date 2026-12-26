import json,hashlib
from pathlib import Path
P=Path(__file__).resolve().parents[1]
R=P/'records'
def digest(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for block in iter(lambda:f.read(2**22),b''):h.update(block)
 return h.hexdigest()
m=json.loads((R/'tripo-model.json').read_text())
rows=list(map(json.loads,(R/'frames.jsonl').read_text().splitlines()))
assert len(rows)==20 and len(set(x['path']for x in rows))==20 and all(x['source_sha256']==m['sha256'] and digest(P/x['path'])==x['sha256']for x in rows)
assert digest(P/'model'/m['file'])==m['sha256']
for d in json.loads((P/'tripo/tasks.json').read_text()).values():
 if isinstance(d,dict) and d.get('task_id'):
  assert d['status']=='success'
  if d.get('file'):assert d['digest']==digest(P/'tripo'/d['file'])
assert all('OK' in r for r in (P/'qa/mothers.txt').read_text().splitlines())
files=[]
for folder in ['src','qa','team','records','tripo','review','art','model']:
 files.extend(x for x in (P/folder).rglob('*')if x.is_file() and x.name!='SHA256SUMS' and '__pycache__' not in x.parts and not x.name.startswith('.') and not x.is_symlink())
files+=[P/'index.html',P/'report.html',P/'README.md']
files.extend((P/'work'/k).joinpath('T'+tag,'shoe_'+cam+'.png') for k in ['tripo-layers','tripo-check']for tag,cam in [('01','front'),('06','front'),('09','r45'),('14','r45'),('18','r45')])
with (R/'SHA256SUMS').open('w')as f:
 for file in sorted(set(files)):f.write(digest(file)+'  '+str(file.relative_to(P))+'\n')
print(len(files),'files checked and archived in digest ledger')
