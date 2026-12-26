import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from cameras import *
def patch_object(me,name,freeze=False):
 relpath=next((a.split('=')[1] for a in sys.argv if a.startswith(name+'=')),name+'/patch.npz') if not freeze else name+'/patch.npz'
 path=A/'research'/relpath;patch=np.load(path)
 ids=patch['ids'].astype(np.int32)
 if freeze:
  import snapshot
  (snapshot.freeze_neck if name=='neck' else snapshot.freeze_locks)(me,ids)
 v=np.empty((len(me.vertices),3),np.float32)
 me.vertices.foreach_get('co',v.ravel())
 v[ids]=patch['co'];me.vertices.foreach_set('co',v.ravel());me.update()
 bpy.context.view_layer.update()
 assert me.has_custom_normals
 return dict(vertices=len(ids),sha256=hashlib.sha256(path.read_bytes()).hexdigest())
def update_character(s,head,freeze=False,adjust=True):
 host=next(o for o in s.objects if o.type=='MESH' and '红魔校服与腿靴' in o.name)
 body_info=patch_object(host.data,'neck',freeze)
 locks_info=patch_object(head.data,'locks',freeze)
 t=runpy.run_path(str(A/'research/material/neck.py'))['apply_neck'](bpy)
 if adjust:t['jaw']=runpy.run_path(str(A/'research/material/jaw.py'))['apply_jaw'](bpy)
 if freeze or 'ear' in sys.argv:t['ear']=runpy.run_path(str(A/'research/material/upper.py'))['ear_tint'](bpy)
 t['patches']={'neck':body_info,'locks':locks_info}
 print(t,flush=True)
 return t
def draft(name):
 s,head,orig,clay=build();gpu(s);studio(s,'extra');place(head,orig,'fit')
 update_character(s,head,False,'raw' not in sys.argv)
 out=A/'research'/name;out.mkdir(exist_ok=True)
 keys=['jawL','neckL','half_l90','jawR','half_front','half_l45','rearL','low','napeL','under','front','neckR','locks','locksR','locksL','napeR','half_r90']
 if 'short' in sys.argv:keys=keys[:8]
 if 'nape' in sys.argv:keys=['rearL','neckL','jawL','half_l90','napeL','low','rearR','half_front']
 if 'drape' in sys.argv:keys=['half_front','half_l90','half_l45','locks','locksL','locksR','rearL','neckL','low','front','napeL']
 if 'nape' in sys.argv or 'drape' in sys.argv:keys.extend(['half_r90','jawR'])
 cams={x['id']:(x,camera(s,x['id'],x['m'],x['scale'])) for x in catalog() if x['id'] in keys}
 bpy.context.view_layer.update()
 for k in keys:
  x,c=cams[k];z=(1080 if k!='front' else 1440)/x['h']
  shoot(s,c,round(x['w']*z),round(x['h']*z),14,out/(k+'.png'))
 if 'inspect' in sys.argv:
  from inspect_neck import hide_locks
  hide_locks(s,head)
  for k in ['jawL','rearL']:
   x,c=cams[k];shoot(s,c,1080,1080,14,out/('clear_'+k+'.png'))
def save(mode):
 assert not MODEL.exists(), 'Refuse to overwrite an existing delivery'
 s,head,orig,clay=build();studio(s,mode);place(head,orig,'fit')
 treatment=update_character(s,head,True)
 head.lock_location=(True,)*3;head.lock_rotation=(True,)*3;head.lock_scale=(True,)*3
 s.render.use_persistent_data=False
 shots=catalog();s.frame_start=1;s.frame_end=len(shots);s.cycles.samples=24
 s.render.resolution_x=1440;s.render.resolution_y=2560;s.render.filepath='//../review/custom/'
 s.name='01  A02 · 红魔校服'
 s['A02 | 版本']='D02（双鬓发局部修订） ×  C26B  ·  H02-S  ·  G02'
 s['A02 | 机位']='1 全身  ·  27 半身  ·  41 头肩  ·  66 细节  ·  88 原机位  ·  92 侧颈'
 s['A02 | 灯光']=mode
 cams={}
 for shot in shots:
  name='%02d  %s'%(shot['frame'],shot['title']);o=camera(s,name,shot['m'],shot['scale'])
  o['A02_id']=shot['id'];o['width']=shot['w'];o['height']=shot['h']
  mark=s.timeline_markers.new(name,frame=shot['frame']);mark.camera=o
  cams[shot['id']]=o
  shot['camera']=o.name
  shot['samples']=24 if shot['group']!='detail' else 20
  shot['white_samples']=16
 s.camera=cams['front'];s.frame_set(1)
 neutral=s.copy();neutral.use_fake_user=True;neutral.name='02  A02 · 白模';neutral.view_layers[0].material_override=clay;neutral.cycles.samples=16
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
 dump('assembly.json',dict(body_source=file("source_input.json"),treatment=treatment,lighting=mode,transform=transform('fit').tolist(),head_local_to_world=[list(row) for row in head.matrix_world],geometry=file('measurement.json')['fit'],clay=clay.name,scenes=[s.name,neutral.name],objects=[o.name for o in s.objects if o.type=='MESH']))
 print('writing',MODEL,[(x.name,x.users,x.use_fake_user) for x in bpy.data.scenes],flush=True)
 bpy.ops.wm.save_as_mainfile(filepath=str(MODEL),compress=True,check_existing=True)
if __name__=='__main__':
 args=sys.argv[sys.argv.index('--')+1:]
 (draft if args[0]=='test' else save)(args[1])
