"""E02 integrated body. Only build from the accepted file with frozen mesh + pose keys."""
import bpy,sys,os,json,runpy,gc,hashlib
from types import SimpleNamespace
from pathlib import Path
import numpy as np
from mathutils import Vector,Matrix
sys.dont_write_bytecode=True
P=Path(__file__).resolve().parents[1];B=P.parent;E=B/'E02';F=B/'E02-F01';R=F/'continuation'
sys.path[:0]=[str(P/'src'),str(F/'src')]
import frames,assemble
from frames import read,save,find,sha,sig,field
MODEL=P/'model/Megumin_BaseBody_E02_Integrated.blend'
FP='33f0779fa74a98ce8a5ffbf30a1133e49dcc9ab92e6e8f3c9dead0ce380f7e50'
OLD=read(R/'qa/reopened.json')
assert FP==OLD['sha256']==read(R/'records/model.json')['sha256']
J=read(P/'records/joints.json')
LAYERS=['01 · 标准身体 · 赤足','02 · 标准身体 · 鞋袜']
GEAR='07 · 低帮鞋与短袜'
def open_body(root=P):
 frames.P=root;frames.W=root/'work'
 scene,src=frames.load()
 assert scene.camera.get('E02')=='front'
 return scene,src,find(scene,'E02 | K')
def check_rig(s,current):
 # Use the same E01 geometry and transform tests against the chosen landmark record.
 v=runpy.run_path(str(B/'E01/research/rig/reopened.py'))['check']
 if current:v.__globals__['E']=P
 ref=SimpleNamespace(name='E01.K | Design data only',type='MESH',get=lambda *args:None,data=next(k for k in bpy.data.meshes if k.name.startswith('K · 6544')))
 return v(SimpleNamespace(objects=[*s.objects,ref]))
# Hidden collection 70 has no live depsgraph matrices in a background scene.
# Reconstruct the complete parent chain (including parent inverse) from stored local data.
def world(obj):
 if obj.parent is None:return obj.matrix_basis.copy()
 return world(obj.parent)@obj.matrix_parent_inverse@obj.matrix_basis
def frame(s):
 markers={o['E01_key']:o for o in s.objects if o.get('E01_kind')=='marker'}
 links={o['E01_key']:o for o in s.objects if o.get('E01_kind')=='link'}
 changes=J['calibration']['changes'];assert len(changes)==6
 for key,c in changes.items():
  obj=markers[key];edge=links[key];ref=J['joints'][key]
  assert not obj.children and obj.parent==edge.parent
  assert (world(obj).translation-Vector(c['from'])).length<2e-6
  target=Vector(c['to'])
  obj.location=(world(obj.parent)@obj.matrix_parent_inverse).inverted_safe()@target
  obj['source']=ref['source'];edge['length_BU']=ref['edge_BU']
  p=edge.data.splines[0].points[1]
  p.co=(*(world(edge).inverted_safe()@target),1)
 bpy.context.view_layer.update()
 for k,c in changes.items():assert (world(markers[k]).translation-Vector(c['to'])).length<2e-6
 return check_rig(s,True)
def validate_layers(s):
 assert list(s.view_layers.keys())==LAYERS
 assert s.render.use_single_layer
 result={}
 for i,l in enumerate(s.view_layers):
  assert l.use and not l.material_override
  assert l.layer_collection.children[GEAR].exclude==(i==0)
  on=sorted(o.name for o in l.objects if o.type=='MESH' and not o.hide_render and not o.hide_viewport and not o.hide_get(view_layer=l) and any(not c.hide_render and not c.hide_viewport for c in o.users_collection))
  expect=sorted(x for x in OLD['visible'] if i or not x.startswith('E01.Court.'))
  assert on==expect,(on,expect)
  assert len(on)==[4,20][i]
  result[l.name]=on
 assert len([o for o in s.objects if o.name.startswith('E02 | K')])==1
 assert len(s.timeline_markers)==26
 assert all(m.camera['E02']==list(read(E/'records/shots.json'))[m.frame-1] for m in s.timeline_markers)
 return result
def setup(s,b):
 assert len(s.view_layers)==1 and len(bpy.data.scenes)==1
 first=s.view_layers[0];first.name=LAYERS[0]
 after=s.view_layers.new(name=LAYERS[1])
 first.layer_collection.children[GEAR].exclude=True
 for layer in s.view_layers:
  layer.objects.active=b
  layer.use=True
 s.render.use_single_layer=True
 s.render.use_persistent_data=False;s.render.filepath='//../work/manual_'
 bpy.context.window.view_layer=first
 s.name='01  E02 · 惠惠 · 标准身体'
 s['E02']='E02 静态主流程，采用 E01 K 与已选 F01 R2。独立身体待整体验收。'
 s['F01']='同一连续母体。视图层 01 赤足、02 鞋袜。两层共享同一份网格和形态键。'
 s['E02_input']=FP
 s['E02_joints']=sha(P/'records/joints.json')
 s['E02_ground_BU']=[.018,0.]
 b['E02_source_surface']=OLD['hashes']['xyz']
 b['cover_info']='默认关闭，衣物位为 0。全开 255 隐藏 29765 面。鞋袜位 60。用视图层换鞋时请维持 0。'
 for t in bpy.data.texts:
  if t.name.endswith('阅读说明'):t.name='沿革 · '+t.name
 text=bpy.data.texts.new('00 · E02 身体使用说明')
 text.write("""惠惠 · 标准身体  /  E02 整合版

当前静态输入  E01 K 比例、D02 头、H02-S 双手、F01 R2 双足。E02 | K 是单件连续身体。
切换右上角视图层 01 赤足 / 02 鞋袜。上衣和运动短裤始终保留。默认只渲当前层。
帧 1 / 4 / 7 / 13 / 19 / 22 为正、右斜、右、背、左、左斜，25 / 26 为俯仰。只切机位。
足底世界 Z=0.018，鞋底 Z=0。跨状态比较固定同一相机和身体坐标，平地单独使用时调整整体根偏移。
70 集合保留 106 个静态标记、105 条连线、18 个粗略代理。双跟、前掌内侧与拇趾端已重新定位。四个足部和小腿代理已与新表面对齐。
左手姿态 half、rod 保留。练习服、手套与头部分离。UVMap 用于渲染，E02 Atlas 用于编辑。
遮挡修改器默认关闭且衣物位为零。视图层切换不需要隐藏皮肤。开启遮挡时须同步对应穿着。
静态交付，未绑定或进入 E03。请从同包 index.html 查看完整身体及原图对照。""")
 for screen in bpy.data.screens:
  for a in screen.areas:
   if a.type=='TEXT_EDITOR':a.spaces.active.text=text
   if a.type=='VIEW_3D':
    area=a.spaces.active;area.shading.type='SOLID';area.shading.color_type='MATERIAL'
    area.overlay.show_overlays=False;area.clip_start=.002;area.clip_end=200
    z=area.region_3d;z.view_location=(.035,0,.58);z.view_rotation=s.camera.matrix_world.to_quaternion()
    z.view_distance=1.58;z.view_perspective='ORTHO'
 bpy.context.view_layer.update()
 return validate_layers(s)
def build():
 assert not MODEL.exists()
 s,src,b=open_body(R);assert src==FP
 before=check_rig(s,False)
 assert before['ok'] and not b.modifiers[0].show_viewport and not b.modifiers[0].show_render
 assert sig(field(b.data.vertices,'co',3,'f'))==OLD['hashes']['xyz']
 from fit_proxies import ingest
 proxies=ingest(s,J,world)
 r=frame(s);layers=setup(s,b)
 assert r['ok'] and not bpy.data.libraries and all(i.packed_file for i in bpy.data.images if i.source=='FILE')
 report=dict(input=src,proxy_edits=proxies,rig_before=before,rig=r,views=layers,surface=OLD['hashes']['xyz'],joints=s['E02_joints'])
 if sys.argv[-1]=='preflight':print('PREFLIGHT OK',r);return
 save(P/'records/build.json',report)
 bpy.context.preferences.filepaths.save_version=0
 if hasattr(bpy.context.preferences.filepaths,'file_preview_type'):bpy.context.preferences.filepaths.file_preview_type='NONE'
 gc.collect()
 assert 'FINISHED' in bpy.ops.wm.save_as_mainfile(filepath=str(MODEL),compress=True,relative_remap=False)
 info=dict(file=MODEL.name,bytes=MODEL.stat().st_size,sha256=sha(MODEL),blender=bpy.app.version_string)
 assert info['bytes']>650000000
 save(P/'records/model.json',info);print('E02 INTEGRATED',info,flush=True)
if __name__=='__main__':build()
