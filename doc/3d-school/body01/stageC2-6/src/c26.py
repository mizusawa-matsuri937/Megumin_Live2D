"""C2-6 static review rig. Camera cuts only, no action data or handlers."""
import bpy, sys, math, json, hashlib, os
from mathutils import Vector
from pathlib import Path
sys.dont_write_bytecode=True
D=Path(__file__).resolve().parents[1]
C=D.parent/'stageC2-5c/model/Megumin_School_C25C.blend'
O=D/'model/Megumin_School_C26.blend'
G=D.parent/'stageC/compatible/C01_blender.glb'
H=('c8870139fba8fa36ec74bf7381ac1c22d8aade3043ce7ca8a4ac4e530bf611fa','6c7467e69b9d4dfa1a3d3dd5a92c3c8d57d93d5d6894d2f7e169d38884bd864b')
def digest(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def read(p):return json.loads(p.read_text())
def write(p,a):
 r=json.dumps(a,ensure_ascii=False,indent=2,sort_keys=True)+'\n'
 if p.is_file():assert p.read_text()==r,p
 else:p.write_text(r)
SHOTS=read(D/'records/shots.json')
SCENES=['01  全身 · 原材质','02  局部 · 原材质','03  全身 · 白模','04  局部 · 白模']
WHITE='C26  |  中性白模'
SAMPLES=16
def nm(i):return f'C26 · {i:02}  '+SHOTS[i-1][1]
def frames(ix):return range(11,31) if ix%2 else range(1,11)
def dims(ix):return [1248,1248] if ix%2 else [1120,2000]
def mat(ix):return 'clay' if ix>=2 else 'color'
def matrix(o):return [list(row) for row in o.matrix_world]
def studio(s):
 s.render.engine='CYCLES';s.cycles.device='CPU';s.cycles.use_denoising=True
 s.cycles.samples=SAMPLES;s.cycles.max_bounces=3;s.cycles.diffuse_bounces=1
 s.cycles.use_adaptive_sampling=True;s.cycles.adaptive_threshold=.01;s.cycles.seed=0;s.cycles.use_animated_seed=False
 s.render.resolution_percentage=100;s.render.image_settings.file_format='PNG'
 s.render.image_settings.color_mode='RGB';s.render.image_settings.color_depth='8';s.render.image_settings.compression=30
 s.render.use_stamp=False;s.render.film_transparent=False
 s.render.pixel_aspect_x=1;s.render.pixel_aspect_y=1
 s.view_settings.view_transform='Standard';s.view_settings.look='None';s.view_settings.exposure=0;s.view_settings.gamma=1
 s.render.threads_mode='AUTO';s.render.use_persistent_data=False
def cameras(s):
 # Keep the approved axes. Use the same view volume for the 10 long shots.
 group=bpy.data.collections.new('13   C2-6 验收机位');s.collection.children.link(group)
 T={}
 def place(key,target,az,el,width):
  a,b=map(math.radians,[az,el])
  direction=Vector((math.cos(b)*math.cos(a),math.cos(b)*math.sin(a),math.sin(b)))
  pt=Vector(target)
  T[key]=(list(pt+2.7*direction),list((-direction).to_track_quat('-Z','Y').to_euler()),width,target,(az,el))
 def prior(key,source,scale=1):
  cam=bpy.data.objects['View  |  '+source]
  T[key]=(list(cam.location),list(cam.rotation_euler),cam.data.ortho_scale*scale,list(Vector(cam.location)+cam.rotation_euler.to_quaternion()@Vector((0,0,-2.7))),None)
 for (k,_),(az,el) in zip(SHOTS[:10],[(0,0),(-45,0),(-90,0),(-135,0),(180,0),(135,0),(90,0),(45,0),(-15,24),(12,-12)]):
  place(k,(0,0,.492),az,el,1.076)
 place('upper',(.036,0,.819),0,0,.366)
 place('collar',(.05,0,.906),-19,14,.171)
 place('braid',(.058,-.089,.830),-43,-8,.165)
 place('tie',(.082,0,.800),0,0,.282)
 for side in ['R','L']:
  prior('hand'+side,'hand'+side);prior('palm'+side,'palm'+side)
  prior('cuff'+side,'interior'+side,1.05)
 prior('fingers','detailR',1.06)
 place('belt',(.081,0,.682),-10,6,.116)
 place('waist',(.052,0,.633),0,0,.275)
 place('hem',(.046,0,.591),-45,0,.344)
 place('coat',(-.037,0,.432),-143,3,.567)
 place('legs',(.02,0,.278),0,0,.596)
 place('knees',(.03,0,.38),-10,1,.288)
 place('boots',(.036,0,.177),0,0,.394)
 place('laces',(.042,0,.292),14,-4,.267)
 place('sole',(.044,0,.065),-52,-7,.30)
 assert len(T)==len(SHOTS)==30
 result={}
 for i,(k,label) in enumerate(SHOTS,1):
  data=bpy.data.cameras.new(nm(i));data.type='ORTHO';data.clip_start=.001;data.clip_end=12;data.display_size=.014
  cam=bpy.data.objects.new(nm(i),data);group.objects.link(cam)
  pos,eul,w,t,a=T[k];cam.location=pos;cam.rotation_euler=eul;data.ortho_scale=w
  cam['shot']=k;cam['pixels']=dims(int(i>10));cam['target']=list(t)
  result[k]=dict(frame=i,label=label,object=cam.name,position=list(cam.location),euler=list(cam.rotation_euler),target=t,angles=a,ortho=cam.data.ortho_scale,px=list(cam['pixels']))
 write(D/'records/cameras.json',result)
def configure(s,ix):
 s.name=SCENES[ix];s.use_fake_user=True;studio(s)
 s.render.resolution_x,s.render.resolution_y=dims(ix)
 s.render.filepath=f'//../review/custom/{ix+1:02}_'
 s.view_layers[0].material_override=bpy.data.materials[WHITE] if ix>=2 else None
 s.frame_start=frames(ix).start;s.frame_end=frames(ix).stop-1;s.use_preview_range=False
 s.timeline_markers.clear()
 for i in frames(ix):
  m=s.timeline_markers.new(nm(i).split('· ')[1],frame=i);m.camera=bpy.data.objects[nm(i)]
 s.camera=bpy.data.objects[nm(s.frame_start)];s.frame_set(s.frame_start)
 s['approval']='C25C accepted | C2-6 body-only review'
 s['CameraGuide']='帧 01–10 全身，11–30 局部。按左右方向键切换，F12 渲染。03 和 04 为白模。'
 s['Source SHA256']=H[0]
def build():
 s=bpy.context.scene
 assert Path(bpy.data.filepath).samefile(C) and digest(C)==H[0] and len(bpy.data.scenes)==1
 assert not O.exists()
 assert len([o for o in s.objects if o.type=='MESH'])==22 and len(s.view_layers)==1
 # No changes to scene geometry, materials, the world, lights or existing camera data.
 clay=bpy.data.materials.new(WHITE);clay.use_nodes=True
 p=next(n for n in clay.node_tree.nodes if n.type=='BSDF_PRINCIPLED')
 p.inputs['Base Color'].default_value=(.43,.46,.53,1);p.inputs['Roughness'].default_value=.76
 cameras(s)
 copies=[s,s.copy(),s.copy(),s.copy()]
 for ix,scene in enumerate(copies):
  configure(scene,ix)
  layer=scene.view_layers[0];layer.update()
  for ob in scene.objects:
   ob.select_set(False,view_layer=layer)
   if ob.type in ('LIGHT','CAMERA'):ob.hide_set(True,view_layer=layer)
  layer.objects.active=next(o for o in scene.objects if o.name.startswith('C25B  |  红魔'))
  assert sum(len(o.data.polygons) for o in scene.objects if o.type=='MESH' and not o.hide_render)==20124870
 bpy.context.window.scene=s
 bpy.context.view_layer.update()
 for screen in bpy.data.screens:
  for area in screen.areas:
   if area.type!='VIEW_3D':continue
   sp=area.spaces.active;v=sp.region_3d
   sp.overlay.show_overlays=False;sp.show_region_ui=False
   sp.clip_start=.0001;sp.clip_end=50
   sp.shading.type='SOLID';sp.shading.light='STUDIO';sp.shading.color_type='MATERIAL'
   v.view_perspective='ORTHO';v.view_location=Vector((0,0,.492));v.view_rotation=s.camera.rotation_euler.to_quaternion();v.view_distance=1.32
   sp.camera=s.camera
 for t in bpy.data.texts:
  if t.name.startswith('读我'):
   t.name='读我  |  C2-6 独立验收';t.clear()
   t.write('红魔校服  /  C25C    身体独立验收\n\n场景 01、02 为材质，03、04 为白模。共用同一套网格。\n01、03 选帧 1–10；02、04 选帧 11–30。左右键逐帧切换相机，F12 查看实渲。\n默认是轻量实体分色预览，视图菜单可进入活动摄像机。白模为渲染层覆盖，实体模式不展示。\n左右按角色自身分，右腿绷带，左腿长袜。无头部，无动作或绑定。\n\n'+'\n'.join(f'{i:02}   {b}    {a}' for i,(a,b) in enumerate(SHOTS,1))+'\n\n13 集合为验收镜头。保留源物体与集合命名。左右手和左右手套各自共享数据。\n本文件不含 C01 对照模型。保存修改前请另存副本。\n')
 bpy.context.view_layer.update()
 assert len(bpy.data.meshes)==20 and bpy.context.scene is not None and bpy.context.scene.name==SCENES[0]
 print('SAVE',O,flush=True)
 bpy.ops.wm.save_as_mainfile(filepath=str(O),compress=True,relative_remap=False)
 print('SAVED',O.stat().st_size,digest(O),flush=True)
if __name__=='__main__':build()
