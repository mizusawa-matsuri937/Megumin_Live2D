"""Render from the saved independent C26B only. C26 references are never overwritten."""
from pathlib import Path
import sys
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from common import *
assert Path(bpy.data.filepath).samefile(OUT) and sha(OUT)==read(D/'records/assembly.json')['sha256']
dest=Path(os.environ.get('C26B_RENDER_PATH',str(D/'review')))
dest.mkdir(exist_ok=True,parents=True)
record=dest.parent/'records';record.mkdir(exist_ok=True)
shots=read(C/'records/shots.json');cams=read(C/'records/cameras.json')
close=read(C/'records/closer.json')
def matrix(o):return [list(row) for row in o.matrix_world]
def rig(s):
 b=s.cycles;q=s.render;u=s.view_settings
 return dict(scene=s.name,camera=s.camera.name,xf=matrix(s.camera),projection=[list(i) for i in s.camera.calc_matrix_camera(bpy.context.evaluated_depsgraph_get(),x=q.resolution_x,y=q.resolution_y)],ortho=s.camera.data.ortho_scale,world=s.world.name,
   lights={o.name:[matrix(o),o.data.energy,o.data.shape,o.data.size,list(o.data.color)] for o in s.objects if o.type=='LIGHT'},
   render=[q.engine,b.device,b.samples,b.seed,b.use_animated_seed,b.use_adaptive_sampling,b.adaptive_threshold,b.max_bounces,b.diffuse_bounces,b.use_denoising,b.denoiser,q.film_transparent,q.image_settings.color_depth,q.image_settings.color_mode],
   management=[s.display_settings.display_device,u.view_transform,u.look,u.gamma,u.exposure],size=[q.resolution_x,q.resolution_y,q.resolution_percentage],
   override=getattr(s.view_layers[0].material_override,'name',None))
def render(s,path):
 if not path.exists():
  path.parent.mkdir(exist_ok=True,parents=True)
  print('START',s.name,path.name,flush=True)
  s.render.filepath=str(path);bpy.ops.render.render(write_still=True)
  print('DONE',s.name,path.name,flush=True)
 return sha(path)
def main(ix):
 s=bpy.data.scenes[SC[ix]];bpy.context.window.scene=s
 assert len([o for o in s.objects if o.type=='MESH'])==23
 assert s.cycles.samples==16 and (dark() if ix>=2 else None)==s.view_layers[0].material_override
 mode='color' if ix<2 else 'clay'
 s.render.threads_mode='FIXED';s.render.threads=int(os.environ.get('C26B_THREADS','9'));s.render.use_persistent_data=True
 prev=read(C/f'records/C25C_{ix+1}.json')
 row={}
 order=([11,15,23,27,28,13,20,30] if ix%2 else [1,5,3,7])
 for i in order+[j for j in range(s.frame_start,s.frame_end+1) if j not in order]:
  k=shots[i-1][0];uid=mode+'/'+k
  s.frame_set(i);bpy.context.view_layer.update()
  assert s.camera.name==cams[k]['object']
  r=rig(s);old=prev[uid]['rig'];old['scene']=s.name
  assert r==old,(uid,[x for x in r if r[x]!=old[x]])
  h=render(s,dest/mode/(k+'.png'))
  row[uid]={'sha256':h,'rig':r,'frame':i}
 assert set(row)==set(prev)
 if ix%2==0:
  for k in ['right','left']:
   a=close[k];s.frame_set(a['frame']);cam=s.camera
   cam.location=Vector((.092,cam.location.y,.8395));cam.data.ortho_scale=a['ortho']
   s.render.resolution_x=880;s.render.resolution_y=864;bpy.context.view_layer.update()
   assert matrix(cam)==a['matrix']
   h=render(s,dest/'closer'/(k+'_'+mode+'.png'))
   row['closer/'+k+'_'+mode]=dict(rig=rig(s),sha256=h,frame=a['frame'])
   cam.location=cams['r90' if k=='right' else 'l90']['position'];cam.data.ortho_scale=cams['front']['ortho'];s.render.resolution_x=1120;s.render.resolution_y=2000
 s.render.use_persistent_data=False;write(record/f'C26B_{ix+1}.json',row)
for i in sys.argv[sys.argv.index('--')+1:]:main(int(i))
print('RENDERED',flush=True)
