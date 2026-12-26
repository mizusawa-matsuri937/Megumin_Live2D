"""Substitute head-only studies into the frozen body for the angle sheets."""
from pathlib import Path
import json,sys
root=Path(__file__).resolve().parents[1]/'work/root'
def load(n):
    buf=(root/(n+'.tri')).read_bytes()
    items=json.loads((root/(n+'.json')).read_text())
    result={};pos=0
    for name,info in items.items():
        end=pos+info['tri']*23*4
        result[name]=(info,buf[pos:end]);pos=end
    assert pos==len(buf)
    return result
def merge(n):
    items=load('base')
    study=load(n)
    assert {k for k,(v,_) in items.items() if v['part']=='face'}==set(study)
    items.update(study)
    (root/(n+'full.json')).write_text(json.dumps({k:v for k,(v,b) in items.items()},ensure_ascii=False,indent=1))
    (root/(n+'full.tri')).write_bytes(b''.join(b for v,b in items.values()))
if __name__=='__main__':
    for n in sys.argv[1:]:merge(n)
