import sys
from pathlib import Path
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from cameras import *
s=assemble()
assert read(W/'assembly.json')==read(D/'records/assembly.json')
rig(s)
shots=cameras(s)
(D/'records/cameras.json').write_text(json.dumps(shots,ensure_ascii=False,indent=2))
prepare(s)
path=D/'model/Megumin_School_C24_H02S.blend'
assert not path.exists()
print('Saving',path,flush=True)
bpy.ops.wm.save_as_mainfile(filepath=str(path),compress=True,relative_remap=False)
print('Saved',path.stat().st_size,flush=True)
