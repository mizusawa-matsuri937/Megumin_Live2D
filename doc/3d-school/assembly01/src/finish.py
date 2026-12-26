import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from cameras import *
from snapshot import freeze_neck
def refine(s,freeze=False,patch_name="patch.npz"):
 host=next(o for o in s.objects if o.type=='MESH' and '红魔校服与腿靴' in o.name)
 me=host.data
 patch=np.load(A/'research/neck'/patch_name);ids=patch['ids']
 if freeze:freeze_neck(me,ids)
 v=np.empty((len(me.vertices),3),np.float32);me.vertices.foreach_get('co',v.ravel())
 v[ids]=patch['co'];me.vertices.foreach_set('co',v.ravel());me.update()
 bpy.context.view_layer.update()
 assert me.has_custom_normals
def shade():
 return runpy.run_path(str(A/'research/material/neck.py'))['apply_neck'](bpy)
def draft(mode):
 s,head,orig,clay=build();gpu(s);studio(s,mode);place(head,orig,'fit');refine(s,False,'patch1.npz')
 out=A/'research/refine';out.mkdir(exist_ok=True)
 keys=['jaw','low','nape','jawR','neckline','half_front','half_r45','half_r90','match_face','front']
 cams={x['id']:(x,camera(s,x['id'],x['m'],x['scale'])) for x in catalog() if x['id'] in keys}
 def pic(t,k,n=12):
  x,c=cams[k];z=1040/x['h'] if k!='front' else .625
  shoot(s,c,round(x['w']*z),round(x['h']*z),n,out/(t+'_'+k+'.png'))
 for k in ['jaw','low','half_front']:pic('base',k)
 print(shade())
 for k in keys:pic(mode,k,18 if k in ['half_front','match_face'] else 12)
 s.view_layers[0].material_override=clay
 for k in ['low','nape','jawR']:pic('clay',k)
def save(mode):
 assert not MODEL.exists(), 'Refuse to overwrite an existing delivery'
 s,head,orig,clay=build();studio(s,mode);place(head,orig,'fit')
 refine(s,True);treatment=shade()
 treatment['jaw']=runpy.run_path(str(A/'research/material/jaw.py'))['apply_jaw'](bpy)
 head.lock_location=(True,)*3;head.lock_rotation=(True,)*3;head.lock_scale=(True,)*3
 s.render.use_persistent_data=False
 shots=catalog();s.frame_start=1;s.frame_end=len(shots);s.cycles.samples=24
 s.render.resolution_x=1440;s.render.resolution_y=2560;s.render.filepath='//../review/custom/'
 s.name='01  A01 · 红魔校服'
 s['A01 | 版本']='D02  ×  C26B  ·  H02-S  ·  G02'
 s['A01 | 机位']='1 全身  ·  27 半身  ·  41 头肩  ·  66 细节  ·  88 原机位'
 s['A01 | 灯光']=mode
 cams={}
 for shot in shots:
  name='%02d  %s'%(shot['frame'],shot['title']);o=camera(s,name,shot['m'],shot['scale'])
  o['A01_id']=shot['id'];o['width']=shot['w'];o['height']=shot['h']
  mark=s.timeline_markers.new(name,frame=shot['frame']);mark.camera=o
  cams[shot['id']]=o
  shot['camera']=o.name
  shot['samples']=24 if shot['group']!='detail' else 20
  shot['white_samples']=16
 s.camera=cams['front'];s.frame_set(1)
 neutral=s.copy();neutral.use_fake_user=True;neutral.name='02  A01 · 白模';neutral.view_layers[0].material_override=clay;neutral.cycles.samples=16
 for scene in [s,neutral]:
  scene.camera=cams['front'];scene.frame_set(1)
  assert len([o for o in scene.objects if o.type=='MESH'])==24
 for o in s.objects:o.select_set(False)
 bpy.context.view_layer.objects.active=None
 for area in bpy.context.screen.areas:
  if area.type=='VIEW_3D':
   space=area.spaces.active;space.overlay.show_overlays=False
   space.shading.type='SOLID';space.shading.color_type='MATERIAL';space.shading.light='STUDIO'
   space.region_3d.view_distance=1.75;space.region_3d.view_location=(.04,0,.58)
   space.region_3d.view_rotation=s.camera.matrix_world.to_quaternion();space.region_3d.view_perspective='ORTHO'
   space.clip_start=.001;space.clip_end=30
 s.frame_set(1);s.camera=cams['front']
 bpy.context.window.scene=s
 dump('shots.json',shots)
 dump('assembly.json',dict(treatment=treatment,lighting=mode,transform=transform('fit').tolist(),head_local_to_world=[list(row) for row in head.matrix_world],geometry=file('measurement.json')['fit'],clay=clay.name,scenes=[s.name,neutral.name],objects=[o.name for o in s.objects if o.type=='MESH']))
 print('writing',MODEL,[(x.name,x.users,x.use_fake_user) for x in bpy.data.scenes],flush=True)
 bpy.ops.wm.save_as_mainfile(filepath=str(MODEL),compress=True,check_existing=True)
if __name__=='__main__':
 args=sys.argv[sys.argv.index('--')+1:]
 (draft if args[0]=='test' else save)(args[1])
