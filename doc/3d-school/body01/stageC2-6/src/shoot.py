"""Batch render the four static series. Never save the in-memory C01 scene."""
import sys, time
from pathlib import Path
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from c26 import *
opt=sys.argv[sys.argv.index('--')+1:];v=opt[0]
assert v in ('C01','C25C')
dest=Path(os.environ.get('C26_OUT',str(D/'review')))
shots=read(D/'records/cameras.json')
def older():
 assert digest(G)==H[1]
 bpy.ops.wm.read_factory_settings(use_empty=True)
 s=bpy.context.scene
 bpy.ops.import_scene.gltf(filepath=str(G),import_pack_images=True,merge_vertices=False)
 mesh,=[o for o in s.objects if o.type=='MESH']
 assert len(mesh.data.polygons)==4984276
 with bpy.data.libraries.load(str(O),link=False) as (src,to):
  to.objects=[nm(i) for i in range(1,31)]+['Soft key','Front fill','Back','Edge']
  to.worlds=['Neutral studio'];to.materials=[WHITE]
 for ob in to.objects:s.collection.objects.link(ob)
 s.world=to.worlds[0]
 for ix,sc in enumerate([s,s.copy(),s.copy(),s.copy()]):configure(sc,ix)
 bpy.context.window.scene=s
if v=='C01':older()
else:
 assert Path(bpy.data.filepath).samefile(O) and bpy.context.scene.name==SCENES[0]
assert len(bpy.data.scenes)==4
from mathutils import Matrix
def rig(s):
 b=s.cycles;q=s.render;u=s.view_settings
 return dict(scene=s.name,camera=s.camera.name,xf=matrix(s.camera),projection=[list(i) for i in s.camera.calc_matrix_camera(bpy.context.evaluated_depsgraph_get(),x=q.resolution_x,y=q.resolution_y)],ortho=s.camera.data.ortho_scale,world=s.world.name,
   lights={o.name:[matrix(o),o.data.energy,o.data.shape,o.data.size,list(o.data.color)] for o in s.objects if o.type=='LIGHT'},
   render=[q.engine,b.device,b.samples,b.seed,b.use_animated_seed,b.use_adaptive_sampling,b.adaptive_threshold,b.max_bounces,b.diffuse_bounces,b.use_denoising,b.denoiser,q.film_transparent,q.image_settings.color_depth,q.image_settings.color_mode],
   management=[s.display_settings.display_device,u.view_transform,u.look,u.gamma,u.exposure],size=[q.resolution_x,q.resolution_y,q.resolution_percentage],
   override=getattr(s.view_layers[0].material_override,'name',None))
record={};batches=[int(i) for i in opt[1:]] or [0,1,2,3]
for ix in batches:
 s=bpy.data.scenes[SCENES[ix]]
 bpy.context.window.scene=s
 s.render.threads_mode='FIXED';s.render.threads=int(os.environ.get('C26_THREADS','9'))
 s.render.use_persistent_data=True
 assert s.render.engine=='CYCLES' and s.cycles.samples==SAMPLES
 assert sum(len(o.data.polygons) for o in s.objects if o.type=='MESH' and not o.hide_render)==(20124870 if v=='C25C' else 4984276)
 assert [s.render.resolution_x,s.render.resolution_y]==dims(ix)
 assert s.view_layers[0].material_override==(bpy.data.materials[WHITE] if ix>=2 else None)
 folder=dest/v/mat(ix);folder.mkdir(exist_ok=True,parents=True)
 for i in frames(ix):
  key=SHOTS[i-1][0];path=folder/(key+'.png')
  s.frame_set(i);bpy.context.view_layer.update()
  assert s.camera.name==nm(i),(s.name,i,s.camera.name)
  assert s.camera.data.type=='ORTHO' and s.camera.data.ortho_scale==shots[key]['ortho']
  assert list(s.camera.location)==shots[key]['position']
  r=rig(s)
  if not path.exists():
   t=time.monotonic();print('START',v,mat(ix),i,key,flush=True)
   s.render.filepath=str(path)
   bpy.ops.render.render(write_still=True)
   print('DONE',v,mat(ix),i,key,round(time.monotonic()-t,2),flush=True)
  assert path.stat().st_size>20000
  record[f'{mat(ix)}/{key}']=dict(sha256=digest(path),frame=i,rig=r)
 s.render.use_persistent_data=False
 rec=dest.parent/'records';rec.mkdir(exist_ok=True)
 write(rec/f'{v}_{ix+1}.json',{k:x for k,x in record.items() if x['frame'] in frames(ix) and k.startswith(mat(ix)+'/')})
print('COMPLETE',v,len(record),flush=True)
