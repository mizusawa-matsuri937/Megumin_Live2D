"""Read-only source checks. Outputs are confined to this release."""
from pathlib import Path
import hashlib, json, sys
import numpy as np
from PIL import Image
from cloud import raw
P=Path(__file__).resolve().parents[1]
def sha(p):
 with p.open('rb')as f:return hashlib.file_digest(f,'sha256').hexdigest()
def check():
 files={'../../assembly03/model/Megumin_School_A03.blend':'847f9dca1d778e996bd9830e0846cf29b3a6fc3172f58bc143e1e6dca854c439',
 '../E01/model/Megumin_BaseBody_E01.blend':'439d6586ed64239334195e0c232a51d75ea0ac28bb72154ccde76fc60e227a82',
 '../E02/model/Megumin_BaseBody_E02.blend':'8ae6c065e8ac81a0be5eba8b9a99c7cc38d9032317ea87f4b381065bde7dfe69',
 '../foot-review/F01.png':'c8a07b15a123f1b693d807f67192aaa70a7a1ce29451df7af6d0aff0dba3cc27',
 'tripo/source.glb':'5baa318b0e8d681cf149b4bca036b16cfad1640b9556a6f5c1bed32c27432eb6'}
 r={}
 for path,d in files.items():
  p=P/path; h=sha(p);assert h==d,path
  r[path]=dict(sha256=h,bytes=p.stat().st_size);print(p.name,h,flush=True)
 full=np.array(Image.open(P/'../foot-review/F01.png'))
 assert full.shape==(887,1774,3)
 for k,x in zip(['front','inner','back'],[1,612,1208]):
  p=P/'input'/(k+'.png');assert np.array_equal(full[:,x:x+566],np.array(Image.open(p)))
  r[k]=dict(pixel_equal=True,sha256=sha(p),x=x)
 v,f=raw();assert v.shape==(2499951,3)and f.shape==(4999930,3)and f.max()<len(v)
 r['GLB']={'vertices':len(v),'triangles':len(f)}
 return r
if __name__=='__main__':
 r=check();tag=sys.argv[1];assert tag in ('before','after')
 if tag=='after':assert r==json.loads((P/'qa/before.json').read_text())
 (P/('qa/'+tag+'.json')).write_text(json.dumps(r,indent=2)+'\n')
