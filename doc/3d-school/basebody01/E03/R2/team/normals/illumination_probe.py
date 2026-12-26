"""Quantify rendered, not synthesized, lightness steps in two registered pilots."""
from pathlib import Path
import numpy as np,json,hashlib
from PIL import Image
HERE=Path(__file__).resolve().parent
base=HERE.parents[1]
ledger={r['path']:r for r in map(json.loads,(base/'records/proofs.jsonl').read_text().splitlines())}
result={'scope':'Fixed 5-pixel horizontal RGB means across the same jaw profile. Geometry G → I and shaders both changed, hence not an isolated shader comparison.'}
for cam,x,y0,y1 in [('front',351,385,390),('r45',309,290,295)]:
 records=[]
 for case in ['fairG','fairI']:
  path=f'work/{case}_5_{cam}.png';p=base/path
  d=ledger[path]
  assert hashlib.sha256(p.read_bytes()).hexdigest()==d['sha256']
  assert cases_same(d) if records else True
  cases_same=lambda q,d=d:all(d[n]==q[n] for n in ('matrix','ortho','samples','wh','frame'))
  img=np.array(Image.open(p))[:,:,:3].astype(float)
  m=img[[y0,y1],x-2:x+3].mean(1)
  z=m@np.array([.2126,.7152,.0722])
  records.append(dict(path=path,rows=[y0,y1],column=x,RGB=m.tolist(),gamma_luma=z.tolist(),absolute_change=round(abs(z[1]-z[0]),4)))
 result[cam]=records
(HERE/'illumination.json').write_text(json.dumps(result,ensure_ascii=False,indent=1))
print([[v['absolute_change']for v in result[k]]for k in ['front','r45']])
