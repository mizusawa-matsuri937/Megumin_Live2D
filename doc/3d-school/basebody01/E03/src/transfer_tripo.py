"""Transfer the returned Tripo groups using Blender's native face interpolation.
No hand-authored rig or weights from the rejected trial are used."""
import sys,os,time
sys.dont_write_bytecode=True;sys.path.insert(0,os.path.dirname(__file__))
from common import *
from fbx_probe import imported
from mathutils import Matrix,Vector
D=P/'tripo'
def assign_collection(s,objects,name):
 c=bpy.data.collections.new(name);s.collection.children.link(c)
 for o in objects:
  for old in list(o.users_collection):old.objects.unlink(o)
  c.objects.link(o)
 return c
def align(s,rig,mesh):
 bounds=np.array(next(iter(read(D/'P2_readback.json')['objects'].values()))['bounds'])
 cx,cy,_=bounds.mean(0)
 root=bpy.data.objects.new('Tripo · 对齐 N01',None);s.collection.objects.link(root);rig.parent=root;root.empty_display_size=.02
 root.matrix_world=Matrix(((0,-1,0,-cy),(1,0,0,cx),(0,0,1,.018),(0,0,0,1)))
 rig.name='Tripo · Mixamo 65';rig.data.display_type='STICK';rig.show_in_front=True
 mesh.name='Tripo · P2.0 / 12236'
 assign_collection(s,[root,rig],'00 · Tripo / Mixamo')
 c=assign_collection(s,[mesh],'72 · Tripo P2.0 网格与原权重')
 c.hide_render=True
 bpy.context.view_layer.update()
 return c
def transfer(s,b,h,rig,mesh):
 from bind import fitting,collection
 source=collection(s,'71 · N01 运动衫与短裤设计源',True)
 wear=fitting(s,cloth(s),source)
 selection={'body':b,'head':h,**wear}
 for o in list(bpy.context.selected_objects):o.select_set(False)
 for o in [mesh,*selection.values()]:
  o.hide_viewport=False;o.hide_set(False);o.hide_select=False;o.select_set(True)
 bpy.context.view_layer.objects.active=mesh
 bpy.context.view_layer.update()
 assert len(mesh.vertex_groups)==52 and max(abs(v) for v in coord(mesh).max(0))<1.16
 t=time.monotonic()
 print('TRANSFER',len(bpy.context.selected_objects),coord(mesh).min(0),coord(mesh).max(0),flush=True)
 result=bpy.ops.object.data_transfer(data_type='VGROUP_WEIGHTS',use_create=True,vert_mapping='POLYINTERP_NEAREST',use_object_transform=True,layers_select_src='ALL',layers_select_dst='NAME',mix_mode='REPLACE')
 assert result=={'FINISHED'},result
 print('WEIGHTS',time.monotonic()-t,flush=True)
 out={}
 for k,o in selection.items():
  o.select_set(False)
  assert len(o.vertex_groups)==len(mesh.vertex_groups),(k,len(o.vertex_groups))
  sums=np.fromiter((sum(g.weight for g in v.groups) for v in o.data.vertices),dtype='d',count=len(o.data.vertices))
  out[k]=dict(name=o.name,vertices=len(o.data.vertices),groups=len(o.vertex_groups),empty=int((sums==0).sum()),max_error=float(abs(sums-1).max()),mean_error=float(abs(sums-1).mean()))
  print(k,out[k]['vertices'],out[k]['empty'],out[k]['max_error'],flush=True)
  assert out[k]['empty']==0
  m=o.modifiers.new('Tripo · Mixamo','ARMATURE');m.object=rig;m.use_vertex_groups=True;m.use_bone_envelopes=False
  m.use_deform_preserve_volume=mesh.modifiers[0].use_deform_preserve_volume
  if k=='body':o.modifiers.move(len(o.modifiers)-1,0)
  o['Tripo_binding']=k
  if k in ['gloveL','gloveR','cuff']:o.hide_viewport=True;o.hide_render=True
 save(P/'qa/tripo-transfer.json',out)
 mesh.select_set(False)
 return out
if __name__=='__main__':
 s,b,h=load()
 bpy.context.preferences.filepaths.save_version=0
 s.name='E03 · Tripo P2.0 · 关节检验'
 s.render.fps=24;s.render.fps_base=1.
 s.frame_set(1);bpy.context.window.view_layer=s.view_layers[1];bpy.context.view_layer.update()
 for m in list(s.timeline_markers):s.timeline_markers.remove(m)
 rig,mesh=imported(D/'E03_P2_rig.fbx')
 c=align(s,rig,mesh)
 results=transfer(s,b,h,rig,mesh)
 c.hide_viewport=True
 bpy.context.window.view_layer=s.view_layers[0]
 s.frame_start=0;s.frame_set(0)
 bpy.context.view_layer.update()
 print('REST',len(rig.data.bones),len(results),flush=True)
 v=field(b.evaluated_get(bpy.context.evaluated_depsgraph_get()).data.vertices)
 print('DELTA',np.max(abs(v-field(b.data.vertices))),flush=True)
 rig.select_set(True);bpy.context.view_layer.objects.active=rig
 s.render.filepath='//../work/E03_Tripo_'
 bpy.ops.wm.save_as_mainfile(filepath=str(W/'Tripo_transfer.blend'),compress=True)
