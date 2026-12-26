"""Inline the exact original GLB and a local Three.js/meshoptimizer bundle. Does not load external resources."""
from pathlib import Path
import json,base64,hashlib,sys,subprocess,shutil
D=Path(__file__).resolve().parents[1]
work=Path(sys.argv[1]).resolve()
raw=(D/'raw/Megumin_School_Body_C01.glb').read_bytes()
assert hashlib.sha256(raw).hexdigest()==json.loads((D/'records/original_glb.json').read_text())['sha256']
shutil.copyfile(D/'src/viewer.js',work/'viewer.js')
subprocess.run([str(work/'node_modules/.bin/esbuild'),str(work/'viewer.js'),'--bundle','--minify','--target=chrome114','--outfile='+str(work/'body.min.js')],check=True)
lib=(work/'body.min.js').read_text()
license=(work/'node_modules/three/LICENSE').read_text()
page=(D/'src/viewer.template.html').read_text().replace('__BUNDLE__',lib.replace('</script','<\\/script')).replace('__BODY_GLB__',base64.b64encode(raw).decode())
page+='\n<!-- Three.js r172\n'+license+'\nMeshoptimizer decoder, Copyright (C) 2016-2022 Arseny Kapoulkine, MIT. Same permission and license terms as above.\n-->\n'
out=D/'C01.html';out.write_text(page)
assert base64.b64decode(page.split('type="text/plain">')[1].split('</script>')[0])==raw
print('Offline viewer',out.stat().st_size,'bytes. Original GLB unchanged.')

