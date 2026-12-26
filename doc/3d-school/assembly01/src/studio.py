import bpy,sys,math,runpy,time,os,hashlib
from pathlib import Path
from mathutils import Matrix,Vector
A=Path(__file__).resolve().parents[1];sys.path[:0]=[str(A/'src'),str(A/'qa')]
from fit import *
from probe import B,D
MODEL=A/'model/Megumin_School_A01.blend'
def build():
 bpy.ops.wm.open_mainfile(filepath=str(B),load_ui=False,use_scripts=False)
 s=bpy.data.scenes['01  全身 · Live2D 材质'];bpy.context.window.scene=s;s.frame_set(1)
 clay=next(x for x in bpy.data.scenes if x.name.startswith('03')).view_layers[0].material_override
 clay.use_fake_user=True
 for scene in list(bpy.data.scenes):
  if scene!=s:bpy.data.scenes.remove(scene)
 s.name='A01 · 红魔校服'
 s.timeline_markers.clear()
 for o in list(s.objects):
  if o.type=='CAMERA':bpy.data.objects.remove(o,do_unlink=True)
 with bpy.data.libraries.load(str(D),link=False) as (a,b):
  name=next(iter(file('D02.json')['mesh']));assert name in a.objects
  b.objects=[name]
 head=b.objects[0]
 coll=bpy.data.collections.new('D02   |   头部 · 锁定');s.collection.children.link(coll);coll.objects.link(head)
 orig=Matrix(file('D02.json')['mesh'][name]['matrix'])
 assert head.data and len(head.data.vertices)==2477769
 for im in bpy.data.images:
  if im.packed_file: im.use_fake_user=True
 bpy.context.view_layer.update()
 assert len([o for o in s.objects if o.type=='MESH'])==24
 bpy.context.preferences.filepaths.save_version=0
 s.render.engine='CYCLES';s.render.image_settings.file_format='PNG';s.render.image_settings.color_mode='RGB';s.render.image_settings.color_depth='8';s.render.image_settings.compression=18
 s.render.resolution_percentage=100;s.render.use_persistent_data=True
 s.cycles.max_bounces=3;s.cycles.glossy_bounces=2;s.cycles.transmission_bounces=0;s.cycles.diffuse_bounces=1;s.cycles.sample_clamp_indirect=3
 s.cycles.adaptive_threshold=.014;s.cycles.adaptive_min_samples=8;s.cycles.use_denoising=True
 return s,head,orig,clay
def gpu(s):
 p=bpy.context.preferences.addons['cycles'].preferences
 dev=p.get_devices_for_type('METAL')
 if any(d.type=='METAL' for d in dev):
  p.compute_device_type='METAL'
  for d in dev:d.use=d.type=='METAL'
  s.cycles.device='GPU'
 else:s.cycles.device='CPU'
 print('Device',s.cycles.device,[d.name for d in dev if d.use],flush=True)
def studio(s,mode):
 if mode=='extra':
  studio(s,'d02')
  low=runpy.run_path(str(A/'research/light/trial_rig.py'))['add_lower_panels'](s)
  low[1].location.z-=.060
 elif mode=='trial':runpy.run_path(str(A/'research/light/trial_rig.py'))['setup'](s)
 else:
  d=file('D02.json' if mode=='d02' else 'C26B.json')
  for o,(name,l) in zip([o for o in s.objects if o.type=='LIGHT'],d['light'].items()):
   m=np.array(l['m']);q=.205/H0 if mode=='d02' else 1.
   if mode=='d02':m[:3,3]=m[:3,3]*q+[.06,-q*Y0,.9512-q*CHIN[2]]
   o.matrix_world=Matrix(m.tolist())
   for k in ('shape','color','normalize','spread','use_shadow'):setattr(o.data,k,l[k])
   o.data.size=l['size']*q;o.data.size_y=l['size_y']*q;o.data.energy=l['energy']*q*q
  bg=s.world.node_tree.nodes['Background'];v=d['world']['Background']['inputs'];bg.inputs[0].default_value=v['0Color'];bg.inputs[1].default_value=v['1Strength']
 bpy.context.view_layer.update()
def place(head,orig,key):
 head.matrix_world=Matrix(transform(key).tolist())@orig
 bpy.context.view_layer.update()
 print('pose',key,head.matrix_world,flush=True)
def camera(s,key,m,scale):
 data=bpy.data.cameras.new(key);o=bpy.data.objects.new(key,data)
 s.collection.objects.link(o);data.type='ORTHO';data.ortho_scale=scale;data.clip_start=.001;data.clip_end=18
 o.matrix_world=Matrix(m);return o
def view(target,yaw,el,dist=2.7):
 a,e=np.radians([yaw,el])
 d=Vector((math.cos(a)*math.cos(e),math.sin(a)*math.cos(e),math.sin(e)))
 m=(-d).to_track_quat('-Z','Y').to_matrix().to_4x4()
 m.translation=Vector(target)+dist*d
 return [list(row) for row in m]
def shoot(s,c,w,h,samples,path):
 t=time.monotonic();s.camera=c;s.render.resolution_x=w;s.render.resolution_y=h;s.cycles.samples=samples;s.render.filepath=str(path)
 path.parent.mkdir(exist_ok=True,parents=True)
 print('START',path.stem,w,h,samples,flush=True)
 bpy.ops.render.render(write_still=True,scene=s.name)
 print('DONE',path.name,round(time.monotonic()-t,2),flush=True)
def preview():
 s,head,orig,clay=build();gpu(s)
 cams={}
 for k,t,y,e,scale in [('full',(.035,0,.578),0,0,1.227),('half',(.038,0,.905),0,0,.556),('side',(.038,0,.905),-90,0,.556),('face',(.052,0,1.043),0,0,.275),('neck',(.067,0,.943),-60,-16,.166)]:
  cams[k]=camera(s,k,view(t,y,e),scale)
 out=A/'research/first';out.mkdir(exist_ok=True)
 def pic(t,k,w,h,n=12):shoot(s,cams[k],w,h,n,out/(t+'_'+k+'.png'))
 place(head,orig,'initial');studio(s,'trial')
 pic('initial','full',900,1600,18);pic('initial','half',1100,1320,18);pic('initial','side',850,1020)
 place(head,orig,'fit')
 pic('trial','half',1100,1320,18);pic('trial','side',850,1020);pic('trial','full',900,1600,18)
 pic('trial','neck',850,850)
 for mode in ('d02','body'):
  studio(s,mode);pic(mode,'half',1100,1320,18);pic(mode,'full',720,1280,12)
if __name__=='__main__':preview()
