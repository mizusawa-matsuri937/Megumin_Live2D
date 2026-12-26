import bpy, sys, math, hashlib, time
from pathlib import Path
from mathutils import Matrix
out=Path(__file__).resolve().parent
source=out.parent/'assembly02/model/Megumin_School_A02.blend'
with source.open('rb') as f: assert hashlib.file_digest(f,'sha256').hexdigest()=='4249b718d52036bb49fc7deaa69f0f5ab7eb474cf8301048f7f2b5dd1133992f'
bpy.ops.wm.open_mainfile(filepath=str(source),load_ui=False,use_scripts=False)
p=bpy.context.preferences.addons['cycles'].preferences
p.compute_device_type='METAL'
dev=p.get_devices_for_type('METAL')
for d in dev:d.use=d.type=='METAL'
assert any(d.use for d in dev)
for mode,scene,n in [('color','01  A02 · 红魔校服',12),('clay','02  A02 · 白模',8)]:
 s=bpy.data.scenes[scene];bpy.context.window.scene=s;s.frame_set(1)
 cam=s.camera;s.timeline_markers.clear()
 assert cam.data.type=='ORTHO' and abs(cam.data.ortho_scale-1.227)<1e-4
 s.render.use_persistent_data=True;s.render.resolution_x=1080;s.render.resolution_y=1920;s.render.resolution_percentage=100
 s.render.image_settings.file_format='PNG';s.render.image_settings.color_mode='RGB';s.render.image_settings.compression=12
 s.cycles.device='GPU';s.cycles.samples=n;s.cycles.use_denoising=True;s.cycles.use_animated_seed=False
 folder=out/'frames'/mode;folder.mkdir(exist_ok=True)
 for j in [60,0,120,30,90]+[k for k in range(121) if k%30]:
  dst=folder/f'{j:03}.png'
  if dst.exists() and dst.stat().st_size>50000:continue
  t=time.monotonic()
  theta=math.pi*.5*math.sin((j-60)*math.pi/120)
  x=math.cos(theta);y=math.sin(theta)
  cam.matrix_world=Matrix(((-y,0,x,.035+2.7*x),(x,0,y,2.7*y),(0,1,0,.578),(0,0,0,1)))
  s.camera=cam;s.render.filepath=str(dst);bpy.context.view_layer.update()
  bpy.ops.render.render(write_still=True,scene=scene)
  print('OK',mode,j,round(math.degrees(theta),5),round(time.monotonic()-t,2),flush=True)
 s.render.use_persistent_data=False
