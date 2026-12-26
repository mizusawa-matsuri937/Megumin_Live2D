import sys,os
sys.path.insert(0,os.path.dirname(__file__));sys.dont_write_bytecode=True
from common import *
from cloud_poses import scan
from transfer_tripo import align
from mathutils import Vector,Quaternion,Matrix
D=P/'tripo'
MODEL=P/'model/Megumin_BaseBody_E03_Tripo.blend'
names=['standing_relax','victory_celebration','walk','cast_a_spell','wave_goodbye_01']
samples=[(None,0,'中性 A-Pose'),(0,48,'放松站立'),(0,142,'重心移动'),(1,16,'屈膝蓄力'),(1,20,'起身抬臂'),(1,23,'上举中途'),(1,28,'双手高举'),(1,100,'收臂'),(2,1,'起步'),(2,7,'向前迈步'),(2,13,'单脚支撑'),(2,19,'换脚'),(3,16,'准备'),(3,29,'屈肘转体'),(3,43,'前伸'),(3,71,'收势'),(4,1,'坐姿'),(4,69,'挥手中途'),(4,97,'挥手高点'),(None,0,'恢复 A-Pose')]
def view(s,r):
 for screen in bpy.data.screens:
  for a in screen.areas:
   if a.type=='VIEW_3D':
    x=a.spaces.active;x.region_3d.view_distance=1.4;x.region_3d.view_location=(.035,0,.60);x.region_3d.view_rotation=Vector((-1,0,0)).to_track_quat('-Z','Y');x.region_3d.view_perspective='ORTHO';x.overlay.show_overlays=False;x.shading.type='SOLID';x.shading.color_type='MATERIAL'
    x.clip_start=.002;x.clip_end=100.
 r.select_set(True);bpy.context.view_layer.objects.active=r
 s.frame_start=1;s.frame_end=20;s.frame_set(1)
def data():
 s,r,o=scan()
 keys={a.name.split('|')[-1].split('.')[0]:a for a in bpy.data.actions}
 pose=[]
 for idx,(n,at,title) in enumerate(samples):
  label=names[n] if n!=None else 'rest'
  if n!=None:
   r.animation_data.action=keys[label]
   s.frame_set(at)
   matrices={b.name:np.array(b.matrix_basis) for b in r.pose.bones}
   refs={b.name:np.array(b.matrix) for b in r.pose.bones}
   world=np.array(r.matrix_world)
   pos=np.array(r.matrix_world@r.pose.bones['mixamorig:Hips'].head)
   shift=np.array([.031,0,0])-pos;shift[2]=0
   v=coord(o.evaluated_get(bpy.context.evaluated_depsgraph_get()));shift[2]=.018-v[:,2].min()
  else:
   matrices={b.name:np.eye(4)for b in r.pose.bones}
   refs={b.name:np.array(b.bone.matrix_local)for b in r.pose.bones}
   shift=np.zeros(3)
  pose.append(dict(id=f'T{idx:02}',title=title,frame=idx+1,take=label,sample=at,basis=matrices,matrix=refs,translation=shift))
 save(D/'samples.json',pose)
 r.animation_data.action=None
 for p in r.pose.bones:p.matrix_basis=Matrix.Identity(4)
 for a in keys.values():a.use_fake_user=True
 apply(s,r,pose)
 view(s,r)
 bpy.context.preferences.filepaths.save_version=0
 bpy.ops.wm.save_as_mainfile(filepath=str(D/'Tripo_P2_five_actions.blend'),compress=True)
def apply(s,r,pose):
 for m in list(s.timeline_markers):s.timeline_markers.remove(m)
 for b in r.pose.bones:b.rotation_mode='QUATERNION'
 root=r.parent;pos=root.location.copy()
 for rec in pose:
  f=rec['frame'];root.location=pos+Vector(rec['translation'])
  root.keyframe_insert('location',frame=f)
  for k,M in rec['basis'].items():
   b=r.pose.bones[k];b.matrix_basis=Matrix(M)
   for p in ('rotation_quaternion','location','scale'):b.keyframe_insert(p,frame=f)
  s.timeline_markers.new(rec['id']+' · '+rec['title'],frame=f)
 for ob,n in [(r,'Tripo · 20 个离散姿态'),(root,'Tripo · 观察原点')]:
  a=ob.animation_data.action;a.name=n
  for st in a.layers[0].strips:
   for bag in st.channelbags:
    for c in bag.fcurves:
     for k in c.keyframe_points:k.interpolation='CONSTANT'
 s.frame_set(2);s.frame_set(1)
 view(s,r)
def main():
 s,b,h=load(W/'Tripo_transfer.blend')
 bpy.context.preferences.filepaths.save_version=0
 r=find(s,'Tripo · Mixamo')
 if '--layers' in sys.argv:
  import tripo_layers
  tripo_layers.project(s)
 # Every display mesh shares the source pivot, exactly as in the Tripo FBX.
 # A moving parent on the armature alone would change the inverse bind space.
 r.parent.animation_data_clear()
 bpy.context.view_layer.update()
 for target in s.objects:
  if target.get('Tripo_binding'):
   assert target.parent is None
   target.parent=r.parent
   target.matrix_parent_inverse=r.parent.matrix_world.inverted()
 md=next(m for m in b.modifiers if m.type=='NODES')
 md.properties.inputs[b['mask_socket']]['value']=3
 md.show_viewport=md.show_render=True
 b['cover_info']='Tripo · 位 3 使用 N01 原有短袖短裤可逆覆盖。验交时关闭 NODES，检查完整几何。'
 rows=read(D/'samples.json')
 apply(s,r,rows)
 s.camera=next(o for o in s.objects if o.get('E02')=='front')
 s['Tripo']='P2.0 smart low poly + Mixamo + five preset motion samples. Mesh unaltered. For inspection only.'
 t=bpy.data.texts.new('00 · E03 Tripo 试验说明')
 t.write('E03  /  Tripo 智能网格 P2.0、Mixamo 绑定与动作回读\n1 与 20 恢复中性。2–19 均取 Tripo 返回动作。仅对齐观察原点及 P2 网格底面。\n遮挡位 3 即原短袖、短裤，关闭身体上的几何节点显示完整接触面。01 赤足 / 02 鞋袜。00 为 65 骨 Armature，启用叠加查看。72 为 Tripo 原始网格，打开前请先隐藏原角色显示层。\n70 为 N01 静态定位参考。71 为短袖短裤原始控制层。原始手型键保持关闭。G02 等由原对象显隐切换。\n独立实验，不代表原 20 个 P 姿势已通过。先用同目录上级的 index.html 检查实渲与局限。\n\n')
 for d in rows:t.write('%02d   %s  %s   %s [%d]\n'%(d['frame'],d['id'],d['title'],d['take'],d['sample']))
 for screen in bpy.data.screens:
  for a in screen.areas:
   if a.type=='TEXT_EDITOR':a.spaces.active.text=t
 bpy.ops.wm.save_as_mainfile(filepath=str(MODEL),compress=True)
 save(P/'records/tripo-model.json',dict(file=MODEL.name,sha256=sha(MODEL),bytes=MODEL.stat().st_size,source=N01,blender=bpy.app.version_string,rig=bpy.context.scene['Tripo'],frames=20))
if __name__=='__main__':
 if sys.argv[-1]=='--data':data()
 else:main()
