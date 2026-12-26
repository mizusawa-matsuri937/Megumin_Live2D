"""Convert the approved K snapshot into the E02 master. Run only in a factory process."""
import sys,os,bpy,runpy,gc
from mathutils import Matrix
sys.dont_write_bytecode=True;sys.path.insert(0,os.path.dirname(__file__))
from field import *
from book import shots
TRIAL='trial' in sys.argv
MODEL=E/('work/trial.blend' if TRIAL else 'model/Megumin_BaseBody_E02.blend')
def note(*args):print(*args,flush=True)
def find(s,k):return next(o for o in s.objects if o.name.startswith(k))
def getcol(k):return next(c for c in bpy.data.collections if c.name.startswith(k+' ·'))
def add_mask(body):
 ng=bpy.data.node_groups.new('E02 · 可逆遮挡 / 0 显示全部','GeometryNodeTree')
 for direc in ['INPUT','OUTPUT']:ng.interface.new_socket(name='Geometry',in_out=direc,socket_type='NodeSocketGeometry')
 bits=ng.interface.new_socket(name='衣物位 · 0 至 255',in_out='INPUT',socket_type='NodeSocketInt')
 bits.default_value=0;bits.min_value=0;bits.max_value=255
 bits.description='1 短袖  2 短裤  4/8 左右袜  16/32 左右鞋  64/128 左右 G02'
 def node(k,x,y):
  n=ng.nodes.new(k);n.location=(x,y);return n
 inp=node('NodeGroupInput',-680,120);out=node('NodeGroupOutput',330,120);link=ng.links.new
 attr=node('GeometryNodeInputNamedAttribute',-680,-100);attr.data_type='INT';attr.inputs['Name'].default_value='E02 Cover'
 band=node('FunctionNodeBitMath',-400,-70);band.operation='AND'
 link(attr.outputs['Attribute'],band.inputs[0]);link(inp.outputs[1],band.inputs[1])
 gt=node('FunctionNodeCompare',-195,-70);gt.data_type='INT';gt.operation='GREATER_THAN'
 a,b=[x for x in gt.inputs if x.type=='INT' and x.enabled][:2];link(band.outputs[0],a);b.default_value=0
 hide=node('GeometryNodeDeleteGeometry',60,120);hide.domain='FACE';hide.mode='ALL'
 link(inp.outputs[0],hide.inputs['Geometry']);link(gt.outputs[0],hide.inputs['Selection']);link(hide.outputs['Geometry'],out.inputs[0])
 mod=body.modifiers.new(ng.name,'NODES');mod.show_render=False;mod.show_viewport=False;mod.node_group=ng
 mod.properties.inputs[bits.identifier]['value']=0;body['mask_socket']=bits.identifier
def palette(m):
 t=m.node_tree
 data={}
 for label,node,slot in [('shadow','Peach half-tone',1),('half','Peach half-tone',2),('light','Common skin',2),('edge','Edge warmth',2),('contour','Warm contour',0)]:
  c=np.asarray(t.nodes['Complexion · '+node].inputs[slot].default_value)[:3];rgb=np.rint(255*np.where(c<=.0031308,c*12.92,1.055*c**(1/2.4)-.055)).astype(int)
  data[label]={'linear':c.tolist(),'sRGB':'#'+''.join('%02X'%x for x in rgb)}
 return data
def body_make(s,old,hand,shirt,shorts):
 D=masterdata()
 for k,v in D.items():assert sig(v)==meta['sha256'][k],k
 V,F=D['V'],D['F'];q=D['body_q'];m=bpy.data.meshes.new('E02 · K / H02-S / 上颈')
 m.vertices.add(len(V));m.vertices.foreach_set('co',V.ravel());m.loops.add(nl)
 loops=np.concatenate([q.ravel(),F[nq*2:].ravel()])
 m.loops.foreach_set('vertex_index',loops);m.polygons.add(nf)
 start=np.arange(nf,dtype='i')*3+np.minimum(np.arange(nf,dtype='i'),nq)
 m.polygons.foreach_set('loop_start',start)
 m.polygons.foreach_set('use_smooth',np.ones(nf,bool));m.update(calc_edges=True)
 assert len(m.loop_triangles)==nt
 audit=dict(loophash=sig(loops),triangulation=sig(field(m.loop_triangles,'vertices',3)),uv={},fields={},poses={})
 note('CAGE',len(m.vertices),len(m.polygons),m.has_custom_normals,'TRI',audit['triangulation']==sig(F))
 assert audit['triangulation']==sig(F)
 mats=[old.data.materials[0],hand.data.materials[0]]
 for mat in mats:m.materials.append(mat)
 assert palette(mats[0])==palette(mats[1])
 writej('work/palette.json' if TRIAL else 'records/palette.json',palette(mats[0]))
 reg=reduce(D['region']);source=reduce(D['source']);parent=reduce(D['parent'])
 mid=np.isin(reg,[19,29]).astype('i')
 m.polygons.foreach_set('material_index',mid)
 kit=np.zeros(nf,'i')
 for i,ob in enumerate([shirt,shorts]):
  keys=field(ob.data.attributes['Cage Face'].data,'value');kit[:nq][np.isin(parent[:nq],keys)]=i+1
 assert kit[:nq].max()==2
 for name,values in [('E02 Region',reg),('Cage Face',parent),('E02 Source',source),('E02 Kit',kit)]:
  m.attributes.new(name,'INT','FACE').data.foreach_set('value',values.astype('i'))
 m.attributes.new('Fingertip detail','FLOAT','POINT').data.foreach_set('value',D['tint'])
 cv=runpy.run_path(str(E/'src/coverage.py'))
 mask,guard=cv['from_arrays'](V,F,D['region'],D['parent'],include_guards=True)
 cv['blender_fields'](m,reduce(mask),reduce(guard))
 for k in ['E02 Region','Cage Face','E02 Source','E02 Kit','E02 Cover','E02 Guard','material_index']:
  audit['fields'][k]=sig(field(m.attributes[k].data,'value'))
 note('ATTR',list(audit['fields']))
 uv,stat=pack(D,TRIAL)
 for name,a in uv.items():
  layer=m.uv_layers.new(name=name,do_init=False);layer.uv.foreach_set('vector',a.ravel())
  assert sig(field(layer.uv,'vector',2,'f'))==stat['channels'][name]
 m.uv_layers.active_index=1;m.uv_layers['UVMap'].active_render=True
 writej('work/trial_atlas.json' if TRIAL else 'records/atlas.json',stat)
 audit['uv']=stat['channels']
 del uv
 m.update();note('UV',stat['coverage'])
 ob=bpy.data.objects.new('E02 | K · 连续静态母体',m);getcol('02').objects.link(ob)
 ob.pass_index=2;ob['role']='E02 master · neck / both hands / feet';ob['cover_info']='见修改器。默认禁用，0 完整母体。'
 ob.shape_key_add(name='Basis',from_mix=False)
 lo,hi=sp['handL']['v'];ids=D['v_handL']
 for pose in ['half','rod']:
  raw=field(hand.data.shape_keys.key_blocks[pose].data,'co',3,'f')
  a=V.copy();a[lo:hi]=raw[ids]
  dist=np.linalg.norm(a[D['wristL_rings']]-V[D['wristL_rings']],axis=1).max()
  note('POSE',pose,dist);assert dist<1e-7
  key=ob.shape_key_add(name=pose,from_mix=False);key.data.foreach_set('co',a.ravel());key.value=0
  audit['poses'][pose]=dict(hash=sig(a),wrist_delta=float(dist),changed_vertices=int(np.any(a!=V,axis=1).sum()))
 add_mask(ob);m.update();note('MOD',ob.modifiers[0].name)
 writej('work/trial_build.json' if TRIAL else 'records/build.json',audit)
 return ob
def main():
 source=O/'model/Megumin_BaseBody_E01.blend'
 assert sha(source)=='439d6586ed64239334195e0c232a51d75ea0ac28bb72154ccde76fc60e227a82'
 assert TRIAL or not MODEL.exists(),'Choose a new output if a master already exists'
 bpy.ops.wm.open_mainfile(filepath=str(source),load_ui=False,use_scripts=False)
 s=bpy.context.scene
 old=find(s,'E01.K | Body');hand=find(s,'Hand.L');head=find(s,'04   D02')
 shirt=find(s,'E01.K | Practice');shorts=find(s,'E01.K | Track')
 head.shape_key_remove(head.data.shape_keys.key_blocks['E01 · S 双鬓'])
 for ob in [*getcol('71').objects,*getcol('92').objects,find(s,'Hand.R'),find(s,'A03 | 颈')]:bpy.data.objects.remove(ob,do_unlink=True)
 bpy.data.orphans_purge(do_recursive=True)
 body=body_make(s,old,hand,shirt,shorts)
 # Keep a raw editable cage datablock. It is not an object or an extra surface in the scene.
 old.data.use_fake_user=True;old.data.name='K · 6544 四边控制面 / 设计源'
 for ob in [old,hand]:bpy.data.objects.remove(ob,do_unlink=True)
 for k in ['03','04','71','92']:bpy.data.collections.remove(getcol(k))
 kit=bpy.data.collections.new('03 · 独立短袖与短裤');s.collection.children.link(kit)
 for ob in [shirt,shorts]:kit.objects.link(ob);getcol('02').objects.unlink(ob)
 getcol('02').name='02 · E02 连续身体'
 for mk in list(s.timeline_markers):s.timeline_markers.remove(mk)
 for ob in list(getcol('90').objects):bpy.data.objects.remove(ob,do_unlink=True)
 for i,(k,x) in enumerate(shots.items()):
  d=bpy.data.cameras.new('E02 · '+k);d.type='ORTHO';d.ortho_scale=x['scale'];d.clip_start=.01;d.clip_end=20;d.display_size=.03
  ob=bpy.data.objects.new('E02 / '+k,d);getcol('90').objects.link(ob);ob.matrix_world=Matrix(x['m']);ob['E02']=k;ob['state']=x['state'];ob['title']=x['title']
  if i==0:s.camera=ob
  if i<26:s.timeline_markers.new(x['title'],frame=i+1).camera=ob
 s.frame_set(1);s.name='01  E02 · 完整静态身体'
 if 'E01'in s:del s['E01']
 s['E02']='K 运动服，1–26 帧仅切机位。02 为单壳母体，03 短袖短裤，默认全表面。'
 for txt in list(bpy.data.texts):
  if txt.name.startswith('E01'):bpy.data.texts.remove(txt)
 bpy.data.texts.new('E02 · 阅读说明').write("""惠惠 · E02 完整静态身体
02 集合只有一件连续母体。含上颈、全部手指和脚趾。头部可拆。
03 为短袖和短裤，07 为独立鞋袜。05、06 手套及左腕试件默认隐藏。
左手从 Basis 伸掌切换 half 或 rod 时同步设置左手套形态键，另一键保持零。两者都不是正式骨骼动画。
UVMap 用在 H02-S 源纹理上。E02 Atlas 为单独展开层，勿将旧法线图直接换到新图集。
修改器默认禁用。0 保留所有面，1 短袖，2 短裤，4 / 8 左右袜，16 / 32 左右鞋，64 / 128 左右手套，可相加。
修改器仅用于匹配衣物与当前静态姿态。E02 Guard 标记受保护面。70 为静止骨点与碰撞代理。
设计源四边控制网格保存在数据块 K · 6544 四边控制面 / 设计源。主表面保留 95,488 个细分四边面。
另见同包 README.md 和 index.html。""")
 bpy.context.view_layer.update()
 for ob in s.objects:
  if ob.type in ('CAMERA','LIGHT'):ob.hide_set(True)
 for sc in bpy.data.screens:
  for area in sc.areas:
   if area.type!='VIEW_3D':continue
   q=area.spaces.active;q.shading.color_type='MATERIAL';q.shading.type='SOLID';q.overlay.show_overlays=False;q.clip_start=.002;q.clip_end=200
   v=q.region_3d;v.view_location=(.035,0,.578);v.view_rotation=s.camera.matrix_world.to_quaternion();v.view_distance=1.58;v.view_perspective='ORTHO'
 bpy.context.view_layer.objects.active=body
 bpy.data.orphans_purge(do_recursive=True);gc.collect()
 assert not list(bpy.data.libraries)
 assert len(getcol('02').objects)==1
 s.render.use_persistent_data=False
 if TRIAL:
  note('TRIAL COMPLETE',s.name,len(shots));return
 bpy.context.preferences.filepaths.save_version=0
 writej('records/shots.json',shots)
 note('SAVE',MODEL)
 bpy.ops.wm.save_as_mainfile(filepath=str(MODEL),compress=True,relative_remap=False)
 writej('records/model.json',dict(file=MODEL.name,bytes=MODEL.stat().st_size,sha256=sha(MODEL),cameras=len(shots),blender=bpy.app.version_string))
 note('SAVED',MODEL)
if __name__=='__main__':main()
