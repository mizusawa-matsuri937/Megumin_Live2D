"""Update only the initial review view, scene label and in-file note. No new cameras or lights."""
from pathlib import Path
import bpy,json,sys
from mathutils import Vector
D=Path(__file__).resolve().parents[1]
def save(s):
 path=D/'model/Megumin_School_C25C.blend'
 assert not path.exists()
 import compare
 s.name='C25C  |  正面裙褶 · 材质修正'
 cam=compare.view(s,'waist')
 s['approval']='C25C | Front skirt fold only | Review'
 s['CameraGuide']='F12 waist / fold material check. C25B cameras, lights and geometry preserved.'
 for screen in bpy.data.screens:
  for area in screen.areas:
   if area.type!='VIEW_3D':continue
   sp=area.spaces.active;view=sp.region_3d
   view.view_location=Vector((.070,0.,.627));view.view_rotation=cam.rotation_euler.to_quaternion();view.view_distance=.289;view.view_perspective='ORTHO'
 for n in bpy.data.texts:
  if '读我' in n.name:
   n.name='读我  |  C25C 裙褶';n.clear()
   n.write('C25C  ·  正面裙褶修正\\n按 F12 查看腰带和裙前褶的材质效果。轻量实体分色不计算材质过渡。\\n本次仅调整主衣身正面内折区域的面材质、Uniform region 和 Dye blend 角点权重。保持 C25B 网格、相机、光照、贴图与其他部件。\\nC25B 的集合和物体命名沿用，便于复查。11 为机位，12 为原有的独立内折片。\\n'.replace('\\n','\n'))
 bpy.context.view_layer.update()

 bpy.ops.wm.save_as_mainfile(filepath=str(path),compress=True,relative_remap=False)
 print('Saved',path.stat().st_size,flush=True)

