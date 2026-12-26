"""Assemble the read-only gallery and explicit candidate-only input manifest."""
from pathlib import Path
from PIL import Image
import json,hashlib
D=Path(__file__).resolve().parents[1]
R=D/'records'
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
book=json.loads((R/'measurements.json').read_text())
selected=json.loads((R/'shortlist.json').read_text())
public={}
def metadata(f):
 j=f.with_suffix('.json')
 if not j.is_file() and f.relative_to(D).as_posix()=='H01/front/v01.png':j=f.parent/'source.json'
 assert j.is_file()
 return j
manifest={'stage':'C2-2','approval':'awaiting_user_image_selection','submitted':False,'credit_spend':0,'proposed_inputs':{},'diagnostic_only':{},'archive':[]}
for key,labels in selected.items():
 public[key]={}; manifest['proposed_inputs'][key]={};manifest['diagnostic_only'][key]={}
 for name,vsn in labels.items():
  s=book[key][name];p=D/key/name/(vsn+'.png')
  assert p.relative_to(D).as_posix()==s['file'] and sha(p)==s['sha256']
  public[key][name]={k:s[k] for k in ('file','length','min_single_span_22_47')}
  group='diagnostic_only' if name.endswith('45') else 'proposed_inputs'
  manifest[group][key][name]={k:s[k] for k in ('file','pixels','sha256')}
 for tag in ('fb','lr'):public[key][tag]=book[key][tag]
for f in sorted(D.glob('H*/*/v*.png')):
 prompt=f.with_suffix('.txt');source=metadata(f)
 assert prompt.stat().st_size>100 and sha(f) in source.read_text(),f
 with Image.open(f) as im:
  assert im.size==(1024,1536) and im.format=='PNG'
  im.verify()
 k,a,_=f.relative_to(D).parts
 manifest['archive'].append(dict(file=str(f.relative_to(D)),selected_for_review=selected[k][a]==f.stem,sha256=sha(f),bytes=f.stat().st_size,prompt=str(prompt.relative_to(D)),provenance=str(source.relative_to(D))))
print(len(manifest['archive']),'originals')
(R/'manifest.json').write_text(json.dumps(manifest,indent=2,ensure_ascii=False)+'\n')
(R/'display.js').write_text('const BOOK='+json.dumps(public,ensure_ascii=False,separators=(',',':'))+';\n')

