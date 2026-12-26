"""Same-light side enlargements and boot contact checks. No save to .blend."""
import sys
from pathlib import Path
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
import numpy as np
from c26 import *
assert Path(bpy.data.filepath).samefile(O) and digest(O)==read(D/'records/reopened.json')['sha256']
s=bpy.context.scene
o,=[o for o in s.objects if o.name.startswith('C25B  |  红魔校服')]
assert np.array_equal(np.array(o.matrix_world)[:3,:3],np.eye(3))
a=np.empty((len(o.data.vertices),3),'f');o.data.vertices.foreach_get('co',a.ravel())
p=a[a[:,2]<.025].astype('d')+np.array(o.matrix_world.translation);del a
checks={}
for limb,side in [('right',-1),('left',1)]:
 shoe=p[p[:,1]*side>0]
 row={}
 for k,sel in [('heel',shoe[:,0]<0),('front',shoe[:,0]>.046),('entire',shoe[:,0]<1)]:
  q=shoe[sel];bt=q[:,2].min()
  row[k]=dict(n=len(q),z_min_BU=bt,minimum_vertex=q[q[:,2].argmin()].tolist(),under_0_0005_BU=int(sum(q[:,2]<.0005)),under_0_001_BU=int(sum(q[:,2]<.001)))
 checks[limb]=row
print(checks,flush=True)
write(D/'records/soles.json',checks)
del p
spot=D/'review/closer';spot.mkdir(parents=True,exist_ok=True)
s.render.threads_mode='FIXED';s.render.threads=int(os.environ.get('C26_THREADS','4'))
s.render.use_persistent_data=True
s.render.resolution_x=880;s.render.resolution_y=864;s.cycles.samples=16
settings={}
for side,fr in [('right',3),('left',7)]:
 s.frame_set(fr);cam=s.camera;assert cam.name==nm(fr)
 cam.location=Vector((.092,cam.location.y,.8395))
 cam.data.ortho_scale=.082
 bpy.context.view_layer.update()
 settings[side]={'matrix':matrix(cam),'frame':fr,'ortho':cam.data.ortho_scale}
 for mode in ('color','clay'):
  k=side+'_'+mode
  print('SPOT',k,flush=True)
  s.view_layers[0].material_override=bpy.data.materials[WHITE] if mode=='clay' else None
  path=spot/(k+'.png')
  if not path.exists():
   s.render.filepath=str(path);bpy.ops.render.render(write_still=True)
  settings[side][mode]=digest(path)
write(D/'records/closer.json',settings)
