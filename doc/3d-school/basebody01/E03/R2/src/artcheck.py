import json,sys
from pathlib import Path
from collections import Counter
D=Path(__file__).resolve().parents[1]
data=json.loads((D/'art/data.js').read_text().split('=',1)[1].strip().rstrip(';'))
seen=set();files=set()
for item in data['items']:
 assert item['id'] not in seen;seen.add(item['id'])
 for f in item['frames']:
  src=(D/f['src']).resolve()
  assert src.is_file()and src.is_relative_to(D.parent)
  files.add(str(src.relative_to(D.parent)))
  if 'thumb' in f: assert (D/f['thumb']).is_file()
 if item['defaultView']=='pair':assert len(set(x['pair']for x in item['frames']))==1
out=dict(items=len(seen),unique=len(files),comparison=sum(i['defaultView']=='pair'for i in data['items']),pose_ids=sorted(seen),resources=sorted(files))
(D/'qa/gallery.json').write_text(json.dumps(out,ensure_ascii=False,indent=1))
print(len(seen),len(files))
