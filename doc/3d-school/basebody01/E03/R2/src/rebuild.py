import os,sys
from pathlib import Path
sys.dont_write_bytecode=True;D=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(D/'src'),str(D.parent/'src')]
from common import *
from bake import curves
from mathutils import Quaternion,Vector
MOD=D/'model/Megumin_E03_R2.blend'
def build():
 assert sha(OUT)==read(P/'records/first-model.json')['sha256']
 assert sha(B/read(B/'CURRENT.json')['model'])==N01
 s,b,h=load(OUT);s.frame_set(1)
 r=next(o for o in s.objects if o.type=='ARMATURE')
 bpy.context.preferences.filepaths.save_version=0
 for ob in [*list(s.objects),*list(bpy.data.shape_keys)]:
  if ob.animation_data and ob.animation_data.action:ob.animation_data_clear()
 for a in list(bpy.data.actions):
  if not a.users:bpy.data.actions.remove(a)
 for m in list(s.timeline_markers):s.timeline_markers.remove(m)
 rows=read(D/'records/control.json');s.frame_start=1;s.frame_end=len(rows)
 s.name='E03 · R2 / Tripo 步态校正'
 s.render.filepath='//../work/manual_'
 insert=curves(r,'R2 · Tripo 步态 / 上身与手腕校正')
 for bn in r.data.bones:
  name=bn.name
  if not any(name in row['q']for row in rows):continue
  Q=bn.matrix_local.to_quaternion().normalized()
  local=[Q.inverted()@Quaternion(row['q'][name])@Q if name in row['q'] else Quaternion() for row in rows]
  for j in range(4):insert(f'pose.bones["{name}"].rotation_quaternion',((i+1,q[j])for i,q in enumerate(local)),j)
 for j in range(3):insert('pose.bones["head"].scale',((i+1,a['scale'])for i,a in enumerate(rows)),j)
 import join
 join.install(b,h,rows)
 for i,a in enumerate(rows):s.timeline_markers.new(a['name'],frame=i+1)
 bpy.context.window.view_layer=s.view_layers[1]
 soles=[o for o in s.objects if 'Last ·' in o.name]
 assert len(soles)==2
 height=[]
 for i,row in enumerate(rows):
  s.frame_set(i+1);g=bpy.context.evaluated_depsgraph_get();z=min(coord(o.evaluated_get(g))[:,2].min()for o in soles)
  height.append(float(-z) if row['key']else 0.)
  print('floor',row['name'],height[-1],flush=True)
 insert('pose.bones["root"].location',((i+1,y)for i,y in enumerate(height)),2)
 save(D/'records/floor.json',height)
 s.frame_set(5)
 t=bpy.data.texts.new('00 · R2 步态试件')
 t.write('R2 · 原始 Tripo walk 动作映射至 E03 分段骨链。时间轴为离散静态，不连续播放。\n1、12 原比例中性，2 放松站立，3 至 9 不同步相。第 5 帧对照原 T09。\n同一步相头部比例试件 5 = 91.8%，10 = 100%，11 = 95.5%。仅头骨等比变换，不改 Basis。\n01 赤足，02 鞋袜。根高按鞋底校正。骨架查看请启用视口叠加。\n')
 for screen in bpy.data.screens:
  for area in screen.areas:
   if area.type=='TEXT_EDITOR':area.spaces.active.text=t
 t.write('R2 颈部修订在身体形态键和头身材质上随试件启用。第 1 和 12 帧均为 N01 原始体表。\n')
 s['R2']='Tripo walk · sampled retarget, N01 preserved'
 bpy.ops.wm.save_as_mainfile(filepath=str(MOD),compress=True)
 save(D/'records/model.json',dict(file=MOD.name,sha256=sha(MOD),bytes=MOD.stat().st_size,rest=N01,control_source=sha(OUT),tripo=sha(P/'tripo/E03_P2_tests.fbx')))
if __name__=='__main__':build()
