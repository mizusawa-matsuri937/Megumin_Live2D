"""Exact C01 orthographic review rig plus wrist, sleeve and finger inspection cameras."""
from assembly import *
def rig(s):
 s.render.engine='CYCLES';s.cycles.device='CPU';s.cycles.samples=12;s.cycles.max_bounces=3;s.cycles.diffuse_bounces=1
 s.cycles.use_denoising=True
 s.render.resolution_percentage=100;s.render.image_settings.file_format='PNG';s.render.image_settings.color_mode='RGB'
 s.view_settings.view_transform='Standard'
 world=bpy.data.worlds.new('Neutral studio');s.world=world;world.use_nodes=True
 n=world.node_tree.nodes;links=world.node_tree.links
 n['Background'].inputs['Color'].default_value=(1,1,1,1);n['Background'].inputs['Strength'].default_value=.64
 panel=n.new('ShaderNodeBackground');panel.inputs['Color'].default_value=(.73,.763,.824,1)
 mix=n.new('ShaderNodeMixShader');lp=n.new('ShaderNodeLightPath')
 links.new(lp.outputs[0],mix.inputs[0]);links.new(n['Background'].outputs[0],mix.inputs[1]);links.new(panel.outputs[0],mix.inputs[2]);links.new(mix.outputs[0],n['World Output'].inputs[0])
 def lamp(name,p,energy,size):
  data=bpy.data.lights.new(name,'AREA');data.energy=energy;data.shape='DISK';data.size=size
  ob=bpy.data.objects.new(name,data);s.collection.objects.link(ob);ob.location=p
  ob.rotation_euler=(Vector((0,0,.51))-ob.location).to_track_quat('-Z','Y').to_euler()
 lamp('Soft key',(1.05,-.84,1.38),16.5,1.55)
 lamp('Front fill',(.94,.80,.46),7,1.3)
 lamp('Edge',(-.95,.42,1.42),12,1.13)
 lamp('Back',(-1.06,-.62,.40),8,1.35)
 
 for ob in list(s.objects):
  if ob.type=='LIGHT':shift(ob,'05   C01 灯光')
 s.render.threads_mode='FIXED';s.render.threads=8;s.render.use_persistent_data=True
 s.cycles.samples=12
 s.render.film_transparent=False
def cameras(s):
 shots={}
 def add(key,tgt,dir,scale,w=880,h=970):
  camdata=bpy.data.cameras.new(key);camdata.type='ORTHO';camdata.ortho_scale=scale;camdata.clip_start=.001;camdata.clip_end=12;camdata.display_size=.035
  cam=bpy.data.objects.new('View  |  '+key,camdata)
  shift(cam,'04   验收机位')
  cam.location=Vector(tgt)+Vector(dir)*2.7
  cam.rotation_euler=(Vector(tgt)-cam.location).to_track_quat('-Z','Y').to_euler()
  cam['pixels']=[w,h]
  shots[key]=dict(position=list(cam.location),target=list(tgt),scale=scale,pixels=[w,h],euler=list(cam.rotation_euler))
 def direct(key,a,b,dest,scale,w,h):
  a,b=map(math.radians,[a,b])
  add(key,dest,(math.cos(a)*math.cos(b),math.sin(a)*math.cos(b),math.sin(b)),scale,w,h)
 for k,(a,b) in {'front':(0,0),'right45':(-45,0),'right90':(-90,0),'back':(180,0),'left90':(90,0),'left45':(45,0),'above':(-15,24),'below':(12,-12)}.items():
  direct(k,a,b,(0,0,.492),1.075,860,1520)
 pose=read(D/'fit/placement.json')
 for side,si in [('R',-1),('L',1)]:
  for key,a in [('hand',si*10),('palm',si*158)]:
   direct(key+side,a,-4,(.062,si*.216,.544),.131,880,970)
  M=Matrix(pose[side]['matrix'])
  def local(k,pt,dr,width,w,h):
   a=M@Vector(pt)
   add(k+side,a,(M.to_3x3()@Vector(dr)).normalized(),width,w,h)
  local('dorsal',(0,-.011,.312),(1,.035,0),.119,1024,1270)
  local('inside',(0,-.006,.314),(-1,.015,-.04),.122,1024,1270)
  local('detail',(.025,-.031,.153),(1,-.11,-.18),.071,1170,950)
  local('thumb',(0,.037,.31),(.68,.72,-.18),.103,984,1190)
  local('profile',(.002,0,.299),(.08,-1,-.04),.120,880,1170)
  local('cuff',(.01,0,.567),(.99,.18,-.34),.111,1250,900)
  local('interior',(.012,0,.655),(.58,.24,-.9),.158,1220,1010)
  local('ends',(.0,-.008,.21),(.154,.23,-1),.091,1000,940)
 return shots
def use_view(s,key):
 ob=bpy.data.objects['View  |  '+key];s.camera=ob
 s.render.resolution_x,s.render.resolution_y=list(ob['pixels'])
 return ob
def prepare(s):
 cam=use_view(s,'handR')
 for ob in list(s.objects):
  ob.select_set(False)
  if ob.type in ('CAMERA','LIGHT'):ob.hide_set(True)
 bpy.context.view_layer.objects.active=next(ob for ob in s.objects if ob.name.startswith('Hand.R'))
 for screen in bpy.data.screens:
  for area in screen.areas:
   if area.type!='VIEW_3D':continue
   sp=area.spaces.active
   sp.overlay.show_overlays=False;sp.clip_start=.0001;sp.clip_end=50
   sp.shading.type='SOLID';sp.shading.light='STUDIO'
   sp.shading.color_type='MATERIAL'
   sp.shading.show_cavity=True;sp.shading.cavity_type='SCREEN'
   sp.shading.curvature_ridge_factor=.40;sp.shading.curvature_valley_factor=.60
   view=sp.region_3d;view.view_perspective='ORTHO';view.view_location=Vector((.056,-.216,.552));view.view_rotation=cam.rotation_euler.to_quaternion();view.view_distance=.179
 s.render.filepath='//../review/custom/'
 s.render.threads_mode='AUTO'
 s.render.use_persistent_data=False
 s.cycles.samples=32
 s.render.resolution_percentage=100
 s['CameraGuide']='Default render handR. Select a View camera in the Outliner and set it active to inspect. Collection 03 toggles the gloves.'
 note=bpy.data.texts.new('读我  |  H02-S + G02')
 note.write('C2-4    H02-S + G02    右手为角色自身右手。\n\n02 保留完整裸手和袖内短前臂，03 为两只可单独隐藏的手套。\n左右手使用共享网格与独立矩阵，左手局部镜像。编辑网格前如需单侧调整，请先设为独立数据。\n材质以 Cycles 实渲为准。打开时为轻量实体显示，F12 默认右手。\n袖内未绑定，上臂尚未制作。工程中不含头部。\n')
 bpy.context.view_layer.update()
