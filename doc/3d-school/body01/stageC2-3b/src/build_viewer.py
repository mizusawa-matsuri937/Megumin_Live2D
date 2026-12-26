"""Inline the exact original GLB and a local Three.js/meshoptimizer bundle. Does not load external resources."""
from pathlib import Path
import json,base64,hashlib,sys,subprocess,shutil
D=Path(__file__).resolve().parents[1]
work=Path(sys.argv[1]).resolve()
raw=(D.parent/'stageC2-3/raw/H02_Right_Hand.glb').read_bytes()
assert hashlib.sha256(raw).hexdigest()==json.loads((D.parent/'stageC2-3/records/original_glb.json').read_text())['sha256']
meta=json.loads((D.parent/'stageC2-3/records/original_glb.json').read_text())
field=(D/'records/field.f64').read_bytes()
sh=json.loads((D/'records/shape.json').read_text())
assert hashlib.sha256(field).hexdigest()==sh['field_sha256']
shutil.copyfile(D/'src/field.mjs',work/'field.mjs')
s=json.loads((D/'records/cameras.json').read_text())
j=json.loads(raw[20:20+int.from_bytes(raw[12:16],"little")])
prims=[p for m in j['meshes'] for p in m['primitives']]
assert all(p.get('mode',4)==4 for p in prims)
n=sum(j['accessors'][p['indices']]['count']//3 for p in prims)
js=(D/'src/viewer.js').read_text()
for placeholder,content in [('__TRI__',str(n)),('__FSHA__',sh['field_sha256']),('__PSHA__',sh['position_sha256']),('__NSHA__',sh['normal_sha256']),('__SHA__',meta['sha256']),('__SIZE__',str(len(raw))),('__SHOTS__',json.dumps(list(s.values()),ensure_ascii=False))]:
 assert placeholder in js
 js=js.replace(placeholder,content)
(work/'viewer.js').write_text(js)
subprocess.run([str(work/'node_modules/.bin/esbuild'),str(work/'viewer.js'),'--bundle','--minify','--target=chrome114','--outfile='+str(work/'body.min.js')],check=True)
lib=(work/'body.min.js').read_text()
license=(work/'node_modules/three/LICENSE').read_text()
page=(D/'src/viewer.template.html').read_text().replace('__BUNDLE__',lib.replace('</script','<\\/script')).replace('__BODY_GLB__',base64.b64encode(raw).decode())
page=page.replace('__FIELD__',base64.b64encode(field).decode())
page+='\n<!-- Three.js r172\n'+license+'\nMeshoptimizer decoder, Copyright (C) 2016-2022 Arseny Kapoulkine, MIT. Same permission and license terms as above.\n-->\n'
out=D/'index.html';out.write_text(page)
assert base64.b64decode(page.split('id="asset" type="text/plain">')[1].split('</script>')[0])==raw
print('Offline viewer',out.stat().st_size,'bytes. Original GLB unchanged.')



