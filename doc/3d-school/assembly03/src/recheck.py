"""Isolated rerender of frame 87. No in-file edits or pixel correction."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from common import *
assert sha(MODEL)==file('model.json')['sha256']
bpy.ops.wm.open_mainfile(filepath=str(MODEL),load_ui=False,use_scripts=False)
s=bpy.data.scenes[file('assembly.json')['scenes'][0]]
bpy.context.window.scene=s
x=next(v for v in file('shots.json') if v['id']=='claspL')
s.frame_set(x['frame'])
assert s.camera['A03_id']==x['id'] and x['frame']==87 and s.camera.name==x['camera']
assert np.allclose(s.camera.matrix_world,x['m'],atol=1e-6)
assert abs(s.camera.data.ortho_scale-x['scale'])<1e-6
assert not s.view_layers[0].material_override
out=A/'qa/isolated';out.mkdir(exist_ok=True,parents=True)
s.render.use_persistent_data=False
if 'cpu' in sys.argv:s.cycles.device='CPU'
else:gpu(s)
t=time.monotonic()
path=out/(s.cycles.device.lower()+'.png')
shoot(s,s.camera,x['w'],x['h'],x['samples'],path)
rec=dict(id=x['id'],mode='color',frame=x['frame'],w=x['w'],h=x['h'],samples=x['samples'],
 path=str(path.relative_to(A)),camera=s.camera.name,scene=s.name,device=s.cycles.device,
 model_sha256=sha(MODEL),sha256=sha(path),seconds=round(time.monotonic()-t,3),isolated=True)
path.with_suffix('.json').write_text(json.dumps(rec,ensure_ascii=False,indent=2)+'\n')
print('STANDALONE',rec,flush=True)
