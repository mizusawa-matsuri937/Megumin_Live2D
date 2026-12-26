"""Blender 5.3 C2-4. Only reads verified body & H02-S and writes into the new stage."""
import bpy,os,sys,math,json,hashlib,gc
from pathlib import Path
import numpy as np
from mathutils import Vector,Matrix
D=Path(__file__).resolve().parents[1]
B=D.parent
W=Path(os.environ.get('C24_TMP',str(D/'records')))
sys.path.insert(0,str(D/'skin'))
from skin_nodes import apply_hand_response
def sha(f):
 with f.open('rb') as fp:return hashlib.file_digest(fp,'sha256').hexdigest()
def read(f):return json.loads(f.read_text())
def colour(*nums):
 return tuple(t/12.92 if t<=.04045 else ((t+.055)/1.055)**2.4 for t in [a/255 for a in nums])+(1,)
def imported(path,label,data_label,mat_label,source_sha):
 assert sha(path)==source_sha
 before=set(bpy.data.objects)
 bpy.ops.import_scene.gltf(filepath=str(path),import_pack_images=True,merge_vertices=False)
 ob,=[o for o in bpy.data.objects if o not in before and o.type=='MESH']
 ob.name=label;ob.data.name=data_label;ob.data.materials[0].name=mat_label
 bpy.context.view_layer.update()
 print('Imported',label,tuple(ob.location),len(ob.data.vertices),len(ob.data.polygons),flush=True)
 return ob
def shift(ob,group):
 if group not in bpy.data.collections:
  col=bpy.data.collections.new(group)
  bpy.context.scene.collection.children.link(col)
 col=bpy.data.collections[group]
 if ob.name not in col.objects:col.objects.link(ob)
 for c in list(ob.users_collection):
  if c!=col:c.objects.unlink(ob)
def matte(name,col,rough=.78):
 m=bpy.data.materials.new(name);m.use_nodes=True
 m.diffuse_color=col
 bs=m.node_tree.nodes.get('Principled BSDF')
 bs.inputs['Base Color'].default_value=col
 bs.inputs['Roughness'].default_value=rough
 bs.inputs['Specular IOR Level'].default_value=.19
 return m,bs
def cloth():
 m,bs=matte('G02  |  蓝紫灰露指手套',colour(83,76,100),.76)
 bs.inputs['Sheen Weight'].default_value=.105
 bs.inputs['Sheen Roughness'].default_value=.69
 bs.inputs['Sheen Tint'].default_value=colour(137,127,161)
 t=m.node_tree;link=t.links.new
 def make(kind,x,y):
  q=t.nodes.new('ShaderNode'+kind);q.location=(x,y);return q
 bs.location=(160,220)
 t.nodes.get('Material Output').location=(550,200)
 q=make('Attribute',-885,370);q.attribute_name='ClothTone'
 a=make('MixRGB',-286,405);a.inputs[1].default_value=colour(58,50,75);a.inputs[2].default_value=colour(104,96,128)
 link(q.outputs['Fac'],a.inputs[0]);link(a.outputs[0],bs.inputs['Base Color'])
 tx=make('TexCoord',-898,-70)
 noise=make('TexNoise',-631,-80)
 noise.inputs['Scale'].default_value=440.;noise.inputs['Detail'].default_value=2.2;noise.inputs['Roughness'].default_value=.45
 link(tx.outputs['Object'],noise.inputs['Vector'])
 bump=make('Bump',-280,-49);bump.inputs['Strength'].default_value=.105;bump.inputs['Distance'].default_value=.000038
 link(noise.outputs['Fac'],bump.inputs['Height']);link(bump.outputs[0],bs.inputs['Normal'])
 return m
def glove():
 cfg=read(D/'records/glove.json')
 src=D/'records/glove.npz'
 assert sha(src)==cfg['sha256'] and cfg['chi']==-8
 a=np.load(src);v=a['verts'];f=a['faces'];zone=a['zone']
 me=bpy.data.meshes.new('G02  |  厚度与开口')
 me.vertices.add(len(v));me.vertices.foreach_set('co',v.ravel())
 me.loops.add(f.size);me.loops.foreach_set('vertex_index',f.ravel())
 me.polygons.add(len(f));me.polygons.foreach_set('loop_start',np.arange(len(f),dtype='i')*3)
 me.polygons.foreach_set('use_smooth',np.ones(len(f),bool))
 me.update(calc_edges=True)
 assert len(me.edges)*2==len(me.polygons)*3
 me.materials.append(cloth())
 att=me.attributes.new('Glove zone  0 cloth  1 lining  2 binding  3 seam','INT','FACE')
 att.data.foreach_set('value',zone.astype('i'))
 tone=np.array([.45,.12,.62,.34])[zone]
 deg=np.bincount(f.ravel(),minlength=len(v))
 c=np.bincount(f.ravel(),np.repeat(tone,3),minlength=len(v))/deg
 for _ in range(3):
  u=c[f].mean(axis=1)
  c=np.bincount(f.ravel(),np.repeat(u,3),minlength=len(v))/deg
 att=me.attributes.new('ClothTone','FLOAT','POINT')
 att.data.foreach_set('value',c.astype('f'))
 me.update()
 return bpy.data.objects.new('Glove.R  |  G02',me)
def assemble(weight=.45,diffuse=.60):
 bpy.ops.wm.read_factory_settings(use_empty=True)
 s=bpy.context.scene
 s.name='C2-4   |   H02-S · 双手适配'
 s.unit_settings.system='NONE'
 rec=read(W/'body.json')
 assert rec['cuff']==sha(D/'cuff/body.npz') and rec['retained']+rec['removed']==4984276
 body=imported(W/'sleeved.glb','C01  |  校服与袖里','C01  |  腕部重建','C01  |  原 PBR',rec['intermediate'])
 shift(body,'01   校服身体')
 me=body.data
 assert len(me.polygons)==rec['triangles']
 k=rec['retained']
 ids=np.empty(len(me.loops),dtype='i')
 me.loops.foreach_get('vertex_index',ids)
 ids=ids.reshape(-1,3)
 print('Join rows',ids[k:k+4],ids[-4:],flush=True)
 assert ids[k:k+4].tolist()==rec['first_patch'] and ids[-4:].tolist()==rec['last_indices']
 del ids
 lining,lb=matte('C2-4  |  深酒红袖里',colour(130,40,70),.79)
 me.materials.append(lining)
 mid=np.zeros(len(me.polygons),dtype='i');mid[k:]=1
 me.polygons.foreach_set('material_index',mid)
 # A new disk chart on the liner faces only, one half of the UV space per sleeve.
 offset=k*3
 uv=np.empty(len(me.loops)*2,dtype='f')
 me.uv_layers.active.data.foreach_get('uv',uv)
 olduv=hashlib.sha256(uv[:offset*2]).hexdigest()
 patch=np.load(D/'cuff/body.npz')
 uv=uv.reshape(-1,2)
 chart=np.load(D/'cuff/lining_uv.npy')
 assert chart.shape==(len(patch['verts']),2)
 uv[offset:]=chart[patch['faces'].ravel()]
 me.uv_layers.active.data.foreach_set('uv',uv.ravel())
 me.uv_layers.active.data.foreach_get('uv',uv.ravel())
 assert hashlib.sha256(uv[:offset]).hexdigest()==olduv
 assert np.array_equal(uv[offset:],chart[patch['faces'].ravel()])
 del uv,mid
 me.update()
 body['original_faces_retained']=k;body['new_sleeve_faces']=rec['added']
 body['original_source']='C01  |  6c7467e69b9d4dfa'
 gc.collect()
 base=imported(B/'stageC2-3b/model/H02-S.glb','Hand.R  |  H02-S','H02-S  |  校准裸手','H02-S  |  D02 肤色调节','22eb46617dcd7c7d02cda3c0ccd936c624d0f082215892bedeec1b92ce5835e5')
 assert len(base.data.polygons)==4915652
 t=base.matrix_world.copy()
 skin=base.data.materials[0];apply_hand_response(skin,weight);skin.diffuse_color=colour(249,211,193)
 skin.node_tree.nodes['C2-4 | Skin diffuse'].inputs['Scale'].default_value=diffuse
 body.data.materials[0].diffuse_color=colour(105,83,96)
 fit=read(D/'fit/placement.json')
 ga=glove()
 transforms={}
 for side in ['R','L']:
  hnd=base if side=='R' else base.copy()
  g=ga if side=='R' else ga.copy()
  hnd.name='Hand.'+side+'  |  H02-S';g.name='Glove.'+side+'  |  G02'
  shift(hnd,'02   H02-S 双手');shift(g,'03   G02 露指手套')
  mat=Matrix(fit[side]['matrix'])
  hnd.matrix_world=mat@t; g.matrix_world=mat
  for ob in (hnd,g):
   ob['anatomical_side']=side
   ob['H02-S']='22eb46617dcd7c7d'
   ob['wrist_center_BU']=fit[side]['fitted_wrist']
   ob['local_mirror']=side=='L'
   ob['space']='Blender +X forward, +Y anatomical left, +Z up'
  bpy.context.view_layer.update()
  transforms[side]=dict(hand=[list(l) for l in hnd.matrix_world],glove=[list(l) for l in g.matrix_world])
  for ob,target in ((hnd,mat@t),(g,mat)):
   assert abs(np.array(ob.matrix_world)-np.array(target)).max()<1.e-6
   assert (ob.matrix_world.determinant()>0)==(side=='R')
 for col in list(bpy.data.collections):
  if not col.objects and not col.children:bpy.data.collections.remove(col)
 s['approval']='C2-4 review  |  H02-S approved  |  hands only'
 s['skin_D02_weight']=weight
 s['C01_sha256']=rec['C01']
 s['glove_sha256']=read(D/'records/glove.json')['sha256']
 report=dict(blender=bpy.app.version_string,scene=s.name,body=rec,transform=transforms,weight=weight,diffuse=diffuse,glove_sha256=s["glove_sha256"],
  objects={x.name:len(x.data.polygons) for x in s.objects if x.type=='MESH'},maps=[[im.name,list(im.size)] for im in bpy.data.images if im.packed_file])
 assert len(report['maps'])==6 and len(report['objects'])==5
 print('Assembled',report['objects'],'maps',report['maps'],flush=True)
 (W/'assembly.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
 return s
