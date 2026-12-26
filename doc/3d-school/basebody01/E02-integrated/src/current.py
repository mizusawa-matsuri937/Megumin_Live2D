"""Resolve the active E02 body without ever falling back to a historical .blend."""
from pathlib import Path
import json,hashlib
BASE=Path(__file__).resolve().parents[2]
def current():
 d=json.loads((BASE/'CURRENT.json').read_text())
 root=(BASE/d['folder']).resolve()
 if not root.is_relative_to(BASE) or d['stage']!='E02':raise RuntimeError('Check the current stage')
 m=json.loads((root/'records/model.json').read_text())
 path=(BASE/d['model']).resolve()
 if path!=root/'model'/m['file'] or m['sha256']!=d['sha256']:raise RuntimeError('Unexpected body record')
 h=hashlib.sha256()
 with path.open('rb')as file:
  for buf in iter(lambda:file.read(2**20),b''):h.update(buf)
 q=json.loads((root/'qa/reopened.json').read_text())
 if not(q['pass_all'] and q['sha256']==h.hexdigest()==d['sha256'] and q['hashes']['xyz']==d['surface_sha256']):raise RuntimeError('Unverified geometry')
 if hashlib.sha256((BASE/d['joints']).read_bytes()).hexdigest()!=d['joints_sha256']:raise RuntimeError('Unverified joint table')
 return path
if __name__=='__main__':print(current())
