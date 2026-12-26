import sys,os,runpy
sys.dont_write_bytecode=True;sys.path.insert(0,os.path.dirname(__file__))
from common import *
from mathutils import Quaternion,Vector
from bind import build,collection
def curves(id,name):
 a=bpy.data.actions.new(name)
 slot=a.slots.new(id_type=id.id_type,name=id.name)
 id.animation_data_create();id.animation_data.action=a;id.animation_data.action_slot=slot
 st=a.layers.new('E03 · 静态试件').strips.new(type='KEYFRAME')
 bag=st.channelbag(slot,ensure=True)
 def insert(path,seq,ix=0):
  c=bag.fcurves.new(path,index=ix)
  seq=list(seq);c.keyframe_points.add(len(seq));c.keyframe_points.foreach_set('co',np.asarray(seq,'f').ravel())
  for z in c.keyframe_points:z.interpolation='CONSTANT'
  c.update()
 return insert

def rod(s):
 o=find(s,'E01 | Grip')
 c=np.array(J['hands']['L']['rod_center_world']);axis=np.array(J['hands']['L']['rod_axis_world'])
 o2=o.copy();o2.data=o.data.copy()
 o2.name='E03 | 验证杆 · 双手';o.users_collection[0].objects.link(o2)
 v=coord(o).astype('d')-c
 a=Vector(axis).rotation_difference(Vector((0,1,0)))
 v=v@np.array(a.to_matrix()).T
 span=np.ptp(v[:,1]);v[:,1]*=.43/span
 o2.data.vertices.foreach_set('co',v.astype('f').ravel());o2.data.update()
 print('BAR',span,v.min(0),v.max(0),flush=True)
 return o,o2
def bake(s,b,h,r,wear):
 args=read(P/'records/states.json');rows=read(P/'records/poses.json')
 st={int(k):args[k] for k in sorted(args,key=int)}
 single,pair=rod(s)
 act=curves(r,'E03 · 20 整身与 '+str(len(rows))+' 组分解试弯')
 for bone in r.data.bones:
  name=bone.name
  if not any(name in v['q']for v in st.values()):continue
  # q_world is relative to the parent in the *rest* world frame.
  B=bone.matrix_local.to_3x3().to_quaternion().normalized()
  qs={f:B.inverted()@Quaternion(v['q'][name])@B if name in v['q'] else Quaternion() for f,v in st.items()}
  for ix in range(4):act('pose.bones["'+name+'"].rotation_quaternion',((f,q[ix]) for f,q in qs.items()),ix)
 for ix in range(3):
  act('pose.bones["root"].location',((f,v['root'][ix])for f,v in st.items()),ix)
 for o in [b,wear['gloveL'],wear['gloveR']]:
  ks=o.data.shape_keys
  ins=curves(ks,'E03 · 握杆互斥 / '+o.name)
  for k in ['rod','E03 · rod.R']:
   if k in ks.key_blocks:
    ins('key_blocks["'+k+'"].value',((f,float(bool(v['pole']) and (k=='rod' or v['pole']=='both')))for f,v in st.items()))
 for obj,mode in [(wear['gloveL'],'glove'),(wear['gloveR'],'glove'),(wear['cuff'],'cuff'),(single,'left'),(pair,'both')]:
  ins=curves(obj,'E03 · 穿戴 / '+obj.name)
  def hidden(v):
   return not (v[mode] if mode in ('glove','cuff') else v['pole']==mode)
  for path in ['hide_viewport','hide_render']:ins(path,((f,int(hidden(v)))for f,v in st.items()))
  if obj==pair:
   for ix in range(3):ins('location',((f,([.242,0,1.129] if v['id']=='P08' else [.304,0,.815])[ix])for f,v in st.items()),ix)
 s.frame_start=1;s.frame_end=max(st);s.frame_step=1
 for row in rows:
  name=row['id']+' · '+row['title']
  if 'main'in row:s.timeline_markers.new(name,frame=row['main'])
  s.timeline_markers.new(name,frame=row['frames']['target'])
 s.render.use_persistent_data=False;s.render.use_single_layer=True
 s.frame_set(8);s.frame_set(1);bpy.context.window.view_layer=s.view_layers[0]
 bpy.context.view_layer.update()
 assert all(not m.camera for m in s.timeline_markers)
 for k in ['gloveL','gloveR','cuff']:assert wear[k].hide_render and wear[k].hide_viewport
 assert not pair.hide_render==False and not single.hide_render==False
 t=bpy.data.texts.new('00 · E03 从这里开始')
 t.write('''惠惠  /  E03 关节工作样件    +X 前  +Y 左  +Z 上
1–20 帧依次是 P00–P19。第 1 或 20 帧恢复中性，8/9 为双手握杆和举杆，10 为咏唱准备，12 为坐姿，17 为踮脚。
101 起每 6 帧一组，次序为静止、25%、50%、75%、目标、复位。标记指向目标。所有帧为离散试件，选择时间轴输入帧号。没有动态插值或自动执行脚本。
右上角视图层 01 赤足 / 02 鞋袜，地面 Z 分别为 0.018 / 0。赤足独立落地可移动 world Z −0.018。
视口右上叠加开关或 Shift+Alt+Z / Shift+Option+Z 检视骨架，00 集合可隐藏。选择骨架进入姿态模式，检查手指时勿叠加 rod 键。
70 集合为原始静态标记和随动粗代理。71 保留原衣片和历史设计笼；关闭高模相应衣片显示后单独检查。身体 E02 可逆遮挡默认关闭。
在动作副本中调试。切换身体及衣层的 Armature 修改器「保持体积」可与普通线性蒙皮对照。单独关闭某层会失配。
''')
 for row in rows:t.write('%3d   %s  %s\n'%(row['frames']['target'],row['id'],row['title']))
 for screen in bpy.data.screens:
  for a in screen.areas:
   if a.type=='TEXT_EDITOR':a.spaces.active.text=t
   if a.type=='VIEW_3D':
    space=a.spaces.active;space.overlay.show_overlays=False;space.shading.type='SOLID';space.shading.color_type='MATERIAL'
    space.clip_start=.002;space.clip_end=200
    rv=space.region_3d
    if rv:
     rv.view_perspective='ORTHO';rv.view_location=(.035,0,.58);rv.view_distance=1.30;rv.view_rotation=s.camera.matrix_world.to_quaternion()
 bpy.context.view_layer.objects.active=r
 return rows
if __name__=='__main__':
 s,b,h,r,w=build()
 save(P/'records/proxies.json',runpy.run_path(str(T/'09/bind_proxy.py'))['bind'](r))
 rows=bake(s,b,h,r,w)
 assert not bpy.data.libraries and s.frame_current==1
 print('SAVE',len(s.objects),len(r.data.bones),len(rows),flush=True)
 bpy.ops.wm.save_as_mainfile(filepath=str(OUT),compress=True)
 save(P/'records/model.json',dict(file=OUT.name,sha256=sha(OUT),bytes=OUT.stat().st_size,source=N01,blender=bpy.app.version_string,bones=len(r.data.bones),frames=s.frame_end,tests=len(rows)))
 print('SAVED',read(P/'records/model.json'),flush=True)
