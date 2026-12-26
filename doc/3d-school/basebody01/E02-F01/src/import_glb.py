from pathlib import Path
import json,struct,hashlib,shutil
F=Path(__file__).resolve().parents[1]
dest=F/'tripo/source.glb'
def header(path):
 with path.open('rb')as f:
  magic,version,length,n,t=struct.unpack('<4sIII4s',f.read(20))
  assert magic==b'glTF'and version==2 and length==path.stat().st_size and t==b'JSON'
  m=json.loads(f.read(n));base=f.tell()+8
 return m,base
if __name__=='__main__':
 if not dest.exists():
  src=Path.home()/'Downloads/F01_H35_ed7e8f01.glb';header(src);shutil.copy2(src,dest)
 m,base=header(dest)
 r=F/'records/tripo.json';a=json.loads(r.read_text())
 a.update(status='success',studio_vertices=2499951,studio_triangles=4999930,mcp='40 tools. get_model_task and get_model_asset both not_found. Neither list shows this task. No new generation.',export_method='Studio GLB, approved single web export',file='tripo/source.glb',sha256=hashlib.sha256(dest.read_bytes()).hexdigest(),size=dest.stat().st_size,balance_after_export=3215)
 r.write_text(json.dumps(a,ensure_ascii=False,indent=2)+'\n')
 print(a['sha256'],a['size'],m.keys(),m.get('extensionsUsed'),m.get('nodes',[])[:2],m['accessors'][:3],m['meshes'][0]['primitives'][0])
