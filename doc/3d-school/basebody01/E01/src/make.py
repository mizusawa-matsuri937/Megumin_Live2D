"""Build once in a factory-startup process. The final views must come from a separate process."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from book import *
import shoes,joints,cuff as wrist_check
MODEL=E/'model/Megumin_BaseBody_E01.blend'
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def wiremesh(ob,collection):
 # Each original control face receives a unit square, interpolated per face.
 w=ob.copy();w.data=ob.data.copy();w.name='E01 | Cage · 环线检查';w.data.name=w.name;collection.objects.link(w)
 w.modifiers[0].uv_smooth='NONE'
 m=w.data;uv=m.uv_layers.new(name='Control Cells',do_init=False)
 uv.uv.foreach_set('vector',np.tile(np.array([0,0,1,0,1,1,0,1],'f'),len(m.polygons)))
 m.materials.clear()
 for name,color in [('衣',(171,196,204)),('裤',(96,132,156)),('肢',(211,221,222)),('环',(219,165,108))]:
  ma=shader('E01 | Quad · '+name,color,.18,.18);m.materials.append(ma)
  nt=ma.node_tree;N=nt.nodes;L=nt.links
  def nd(k,x,y):
   a=N.new('ShaderNode'+k);a.location=(x,y);return a
  u=nd('UVMap',-760,700);u.uv_map=uv.name
  dist=nd('VectorMath',-550,700);dist.operation='SUBTRACT';dist.inputs[1].default_value=(.5,.5,0.);L.new(u.outputs[0],dist.inputs[0])
  ab=nd('VectorMath',-370,700);ab.operation='ABSOLUTE';L.new(dist.outputs[0],ab.inputs[0])
  sep=nd('SeparateXYZ',-160,700);L.new(ab.outputs[0],sep.inputs[0])
  k=nd('Math',40,700);k.operation='MAXIMUM';L.new(sep.outputs[0],k.inputs[0]);L.new(sep.outputs[1],k.inputs[1])
  gate=nd('MapRange',250,700);gate.inputs[1].default_value=.478;gate.inputs[2].default_value=.487;L.new(k.outputs[0],gate.inputs[0])
  ink=nd('Emission',460,800);ink.inputs[0].default_value=(.017,.052,.079,1)
  mix=nd('MixShader',675,560);out=next(n for n in N if n.type=='OUTPUT_MATERIAL');out.location=(890,520)
  L.new(gate.outputs[0],mix.inputs[0]);L.new(next(n for n in N if n.type=='BSDF_PRINCIPLED').outputs[0],mix.inputs[1]);L.new(ink.outputs[0],mix.inputs[2]);L.new(mix.outputs[0],out.inputs[0])
 r=read(m.attributes['E01 Region'].data,'value',1,'i').ravel()
 idx=np.select([np.isin(r,[12,16,22,26]),np.isin(r,[4,15,25]),np.isin(r,[1,2,3,11,21])],[3,1,0],2)
 m.polygons.foreach_set('material_index',idx.astype('i'));m.update()
 w.hide_render=True;w.hide_viewport=True
 return w
def main():
 assert not MODEL.exists(),'already exists, choose a new version before rebuilding'
 assert sha(A/'model/Megumin_School_A03.blend')=='847f9dca1d778e996bd9830e0846cf29b3a6fc3172f58bc143e1e6dca854c439'
 s,head,hands,gloves,P,bodies,fit,socket=init()
 bake(s,hands,gloves)
 dump('records/wrist_normals.json',{k:wrist_check.match_normals(obj_of(hands.objects,'Hand.'+k),bodies['K'][0],k)for k in 'LR'})
 print('NORMAL OK',flush=True)
 rod,cuff=props(s)
 shoe=coll(s,'07 · 低帮鞋与短袜');shoes.build(shoe)
 mark=coll(s,'70 · 关节定位与碰撞体');joints.build(mark);mark.hide_viewport=True;mark.hide_render=True
 wiremesh(bodies['K'][0],coll(s,'71 · 控制环线检查'))
 cc=coll(s,'90 · 正交机位');cc.hide_viewport=False
 shots=layout()
 for i,(key,spec) in enumerate(shots.items()):
  cam=camera(cc,key,spec)
  cam['state']=spec['state'];cam['title']=spec['title']
  if key=='front':s.camera=cam
  if i<26:
   mk=s.timeline_markers.new(spec['title'],frame=i+1);mk.camera=cam
 s.frame_start=1;s.frame_end=26;s.frame_set(1)
 dump('records/shots.json',shots)
 for k,items in bodies.items():
  for ob,id0 in zip(items,['body','shirt','shorts']):ob['E01_part']=id0;ob['E01_design']=k
 bpy.context.view_layer.update()
 for o in s.objects:
  if o.type in ['LIGHT','CAMERA']:o.hide_set(True)
  if o.type=='MESH':o.pass_index=1 if o==head else (2 if o in bodies['K'] else 3 if o in bodies['S'] else 4)
 bpy.context.view_layer.update()
 for sc in bpy.data.screens:
  for area in sc.areas:
   if area.type!='VIEW_3D':continue
   sp=area.spaces.active;sp.shading.color_type='MATERIAL';sp.shading.type='SOLID';sp.overlay.show_overlays=False;sp.clip_start=.002;sp.clip_end=200.
   rv=sp.region_3d;rv.view_location=(.035,0,.578);rv.view_rotation=s.camera.matrix_world.to_quaternion();rv.view_distance=1.58;rv.view_perspective='ORTHO'
 s['E01']= 'K 运动服 / 低帮鞋。S 需同时切换 02、92 集合和头部 K/S 双鬓键。使用 1–26 帧查看相机。'
 s['units']='BU / H=.205. Flat support .018, shoe sole .000'
 info=bpy.data.texts.new('E01 · 阅读说明')
 info.write('惠惠 · E01 独立标准身体\n头为 A03 直接追加，Basis 保留校服静力解，双鬓按当前短袖外层另求解。\n02 集合含 K 身体与短袖短裤，07 为独立鞋袜。切换 S 时同时更换集合与双鬓形态键。\n05 手套、06 左腕试件默认隐藏，请在对象上同时开启视图和渲染。手和手套的 half、rod 键各自独用。杆仅供 rod 状态。\n70 为静止定位与代理，71 为控制环检查。无正式绑定。外部详细说明见 README.md。')
 for key in ('C26  |  中性白模',):bpy.data.materials[key].use_fake_user=True
 bpy.data.orphans_purge(do_recursive=True)
 for lib in list(bpy.data.libraries):
  linked=list(lib.users_id)
  print('append library',lib.name,lib.users,len(linked),[x.name for x in linked[:12]],flush=True)
  for db in linked:db.make_local()
  if not list(lib.users_id):bpy.data.libraries.remove(lib)
 assert not list(bpy.data.libraries)
 gpu(s);s.render.use_persistent_data=False
 bpy.context.preferences.filepaths.save_version=0
 print('SAVE',MODEL,len(shots),len(s.objects),flush=True)
 bpy.ops.wm.save_as_mainfile(filepath=str(MODEL),compress=True,relative_remap=False)
 dump('records/model.json',dict(file=MODEL.name,bytes=MODEL.stat().st_size,sha256=sha(MODEL),cameras=len(shots),blender=bpy.app.version_string))
 print('SAVED',flush=True)
if __name__=='__main__':main()
