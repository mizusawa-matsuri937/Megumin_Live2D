"""Re-render only the previous version for direct, matched-camera diagnostic comparison."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from cameras import *
root=A.parent/'assembly01'
p=root/'model/Megumin_School_A01.blend'
assert hashlib.sha256(p.read_bytes()).hexdigest()==file('base_assembly.json')['sha256']
bpy.ops.wm.open_mainfile(filepath=str(p),load_ui=False,use_scripts=False)
out=A/'research/baseline';out.mkdir(exist_ok=True)
s=next(x for x in bpy.data.scenes if x.name.startswith('01'))
clay=next(x for x in bpy.data.scenes if x.name.startswith('02')).view_layers[0].material_override
bpy.context.window.scene=s;gpu(s);s.timeline_markers.clear();s.render.use_persistent_data=True
shots=[x for x in catalog() if x['id'] in ['rearL','rearR']]
cams=[camera(s,'Compare '+x['id'],x['m'],x['scale'])for x in shots]
bpy.context.view_layer.update()
for suffix,n,material in [('',24,None),('_clay',16,clay)]:
 s.view_layers[0].material_override=material
 for x,c in zip(shots,cams):
  shoot(s,c,x['w'],x['h'],n,out/(x['id']+suffix+'.png'))
dump('baseline_shots.json',shots)
