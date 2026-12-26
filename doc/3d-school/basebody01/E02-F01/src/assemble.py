"""Build the single F01 file. E02 is opened read-only and never saved in place."""
import sys,os,runpy,gc
sys.dont_write_bytecode=True
sys.path.insert(0,os.path.dirname(__file__))
from frames import *
from finish import mix_detail
from build import palette
from field import meta
MODEL=P/'model/Megumin_BaseBody_E02_F01.blend'
BASE=read(E/'records/build.json')
FW=P/'team/06-contact/footwear.py'
ST=read(E/'qa/reopened.json')
def reference_pose(k):
 return ST['hashes']['xyz'] if k in ('Basis','surface') else BASE['poses'][k]['hash']
def parts(s):
 # Guard existing head, hands, independent clothing geometry, accessories and default visibility.
 out={}
 for o in s.objects:
  if o.type!='MESH' or o.name.startswith('E02 | K') or o.get('E01_layer')=='socks':continue
  m=o.data
  out[o.name]={'xyz':sig(field(m.vertices,'co',3,'f')),'loops':sig(field(m.loops,'vertex_index')),
    'materials':[v.name if v else None for v in m.materials],
    'keys':{k.name:[sig(field(k.data,'co',3,'f')),k.value] for k in m.shape_keys.key_blocks} if m.shape_keys else {},
    'matrix':np.asarray(o.matrix_world).round(6).tolist(),'hidden':[o.hide_viewport,o.hide_render]}
 return out
def patches():
 for side in 'LR':
  old=dict(np.load(W/(side+'.npz')));new=dict(np.load(W/('selected'+side+'.npz')))
  ids=old['ids'];assert new['v'].shape==old['v'].shape
  assert np.isfinite(new['v']).all() and (new['v'][:,2]>.01799995).all()
  yield side,old,new,ids
def build():
 assert not MODEL.exists()
 src,orig=load(True)
 assert orig==read(P/'qa/before.json')['../E02/model/Megumin_BaseBody_E02.blend']['sha256']
 body=find(src,'E02 | K');m=body.data
 assert np.array_equal(np.asarray(body.matrix_world),np.eye(4))
 report={'base':orig,'unchanged_parts':parts(src),'pose_hashes':{},'local':{},'attrs':{}}
 assert set(m.shape_keys.key_blocks.keys())=={'Basis','half','rod'}
 for key,verts in [('surface',m.vertices)]+[(k.name,k.data) for k in m.shape_keys.key_blocks]:
  v=field(verts,'co',3,'f');assert sig(v)==reference_pose(key)
  for side,old,new,ids in patches():
   assert np.array_equal(v[ids],old['v'])
   different=np.any(new['v']!=old['v'],axis=1)
   assert different.any() and old['v'][different,2].max()<.300
   v[ids]=new['v']
   report['local'][side]=dict(vertices=len(ids),changed=int(different.sum()),min_world_z=float(new['v'][:,2].min()),
     max_changed_z=float(old['v'][different,2].max()),points=sig(new['v']),geometry_file=sha(W/('selected'+side+'.npz')))
  verts.foreach_set('co',v.ravel());report['pose_hashes'][key]=sig(v)
  assert sig(field(verts,'co',3,'f'))==sig(v)
  del v
 assert report['pose_hashes']['surface']==report['pose_hashes']['Basis']
 for name,channel in [('F01 Nail','nail'),('F01 parameter','uvw')]:
  vec=np.zeros((len(m.vertices),3),'f')
  for _,old,new,ids in patches():vec[ids]=new[channel]
  assert np.isfinite(vec).all()
  a=m.attributes.new(name,'FLOAT_VECTOR','POINT');a.data.foreach_set('vector',vec.ravel());report['attrs'][name]=sig(vec)
  del vec
 m.update();body.update_tag();bpy.context.view_layer.update()
 # The inserted tint is neutral wherever the F01 parameter's gate is zero.
 mat=m.materials[0]
 assert mat!=m.materials[1]
 mix_detail(mat,mat.node_tree.nodes['Complexion · Edge warmth'].outputs[0])
 assert palette(mat)==palette(m.materials[1])==read(E/'records/palette.json')
 print('APPLY FOOTWEAR',flush=True)
 report['gear']=runpy.run_path(str(FW))['apply'](body,socks=True)
 src.name='01  E02-F01 · 惠惠 · 标准身体'
 src['F01']='F01 审图版。身体保留双手形态键和 E02 坐标。07 控制独立鞋袜。'
 body['F01']='双足共用身体的连续四边面。F01 parameter 控制甲缘，F01 Nail 保存原始权重。'
 bpy.data.texts.new('E02-F01 · 阅读说明').write("""惠惠 · 标准身体   E02-F01
本工程保留 E01 K 比例、独立头部和不透明的短袖、短裤。世界 +X 前，+Y 左，+Z 上。
07 集合保留鞋与袜筒。关闭 07 的视口和渲染显示，可查看双足。赤足底 Z=0.018，鞋底 Z=0。
E02 | K 是一件闭合母体，左右五趾在身体上直接成形。Basis、half、rod 同步。
检查属性 F01 Nail 与 F01 parameter 分别存储甲面权重和连续甲缘坐标，原 UVMap、E02 Atlas 均保留。
E02 的可逆遮挡默认关闭。按新足形把鞋口附近可见面恢复为保护面。其余衣物位规则沿用 E02。
1 至 26 帧切换原 E02 机位。全身与材质的验收请打开同包 index.html。
这里只交付静态工程。没有进行骨骼绑定和动态姿态试验。""")
 assert not bpy.data.libraries and len(body.users_collection[0].objects)==1
 assert all(i.packed_file for i in bpy.data.images if i.source=='FILE')
 for sc in bpy.data.screens:
  for a in sc.areas:
   if a.type=='VIEW_3D':
    view=a.spaces.active;view.shading.type='SOLID';view.shading.color_type='MATERIAL'
    view.overlay.show_overlays=False;view.clip_start=.002;view.clip_end=200
    v=view.region_3d;v.view_location=(.035,0,.578);v.view_rotation=src.camera.matrix_world.to_quaternion()
    v.view_distance=1.58;v.view_perspective='ORTHO'
 bpy.context.view_layer.objects.active=body
 bpy.context.preferences.filepaths.save_version=0
 src.render.use_persistent_data=False
 src.render.filepath='//../work/manual_'
 save(P/'records/build.json',report);gc.collect()
 print('SAVE',MODEL,flush=True)
 assert 'FINISHED' in bpy.ops.wm.save_as_mainfile(filepath=str(MODEL),compress=True,relative_remap=False)
 info=dict(file=MODEL.name,bytes=MODEL.stat().st_size,sha256=sha(MODEL),blender=bpy.app.version_string)
 save(P/'records/model.json',info);print(info,flush=True)
if __name__=='__main__':build()
