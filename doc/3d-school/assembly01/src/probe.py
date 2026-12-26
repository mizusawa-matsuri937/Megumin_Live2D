import bpy,sys,numpy as np,json,os
from pathlib import Path
A=Path(__file__).resolve().parents[1]
W=A/'work'; W.mkdir(exist_ok=True)
D=A.parent/'stage1g/blender_d02/model/Megumin_04_D02.blend'
B=A.parent/'body01/stageC2-6b/model/Megumin_School_C26B.blend'
def conv(v):
 try:return [conv(x) for x in v] if not isinstance(v,str) else v
 except TypeError:return v if isinstance(v,(int,float,bool)) or v is None else str(v)
def info(obj,attrs):
 return {k:conv(getattr(obj,k)) for k in attrs.split() if hasattr(obj,k)}
def graph(tree):
 return {n.name:dict(t=n.type,params=info(n,'operation blend_type distribution attribute_name layer_name space interpolation'),img=getattr(getattr(n,'image',None),'name',None),inputs={str(i)+s.name: [s.links[0].from_node.name,s.links[0].from_socket.name] if s.is_linked else conv(getattr(s,'default_value',None)) for i,s in enumerate(n.inputs) if s.enabled},**({'ramp':[[e.position,list(e.color)] for e in n.color_ramp.elements]} if hasattr(n,'color_ramp') else {})) for n in tree.nodes} if tree else {}
def probe(s,tag,geo=True):
 bpy.context.window.scene=s
 s.frame_set(s.frame_start)
 data=dict(name=s.name,frames=[s.frame_start,s.frame_end],world=graph(s.world.node_tree) if s.world else None,light={},mesh={},cam={},view=info(s.view_settings,'view_transform look exposure gamma'),render=info(s.render,'resolution_x resolution_y resolution_percentage engine film_transparent filter_size use_persistent_data'),cycles=info(s.cycles,'samples use_adaptive_sampling adaptive_threshold adaptive_min_samples max_bounces diffuse_bounces glossy_bounces transmission_bounces transparent_max_bounces device use_denoising denoiser pixel_filter_type filter_width sample_clamp_direct sample_clamp_indirect'),clay=str(s.view_layers[0].material_override))
 for o in s.objects:
  if o.type=='LIGHT':
   data['light'][o.name]=dict(m=conv(o.matrix_world),**info(o.data,'type energy color size size_y shape angle spread use_shadow normalize'))
  if o.type=='CAMERA':
   data['cam'][o.name]=dict(m=conv(o.matrix_world),**info(o.data,'type ortho_scale lens shift_x shift_y clip_start clip_end'))
  if o.type!='MESH' or not geo:continue
  me=o.data; M=np.array(o.matrix_world)
  v=np.empty((len(me.vertices),3),np.float32);me.vertices.foreach_get('co',v.ravel())
  v=(v@M[:3,:3].T+M[:3,3]).astype('f')
  names=[x.name if x else '-' for x in me.materials]
  print(tag,o.name,len(v),len(me.polygons),v.min(0),v.max(0),flush=True)
  meta=dict(matrix=M.tolist(),mesh=me.name,n=len(v),p=len(me.polygons),bb=[v.min(0).tolist(),v.max(0).tolist()],custom=me.has_custom_normals,mods=[m.name for m in o.modifiers],parent=str(o.parent),attrs=[(a.name,a.domain,a.data_type) for a in me.attributes],mats=names)
  data['mesh'][o.name]=meta
  if tag=='D02':np.save(W/'head_all.npy',v)
  mask=(v[:,2]<.66) if tag=='D02' else (v[:,2]>.705)
  if not mask.any():continue
  if len(me.loops)==3*len(me.polygons):
   f=np.empty((len(me.polygons),3),np.int32);me.loops.foreach_get('vertex_index',f.ravel());mat=np.empty(len(f),np.int32);me.polygons.foreach_get('material_index',mat)
  else:
   me.calc_loop_triangles();f=np.empty((len(me.loop_triangles),3),np.int32);me.loop_triangles.foreach_get('vertices',f.ravel());mat=np.empty(len(f),np.int32);me.loop_triangles.foreach_get('material_index',mat)
  fi=np.flatnonzero(mask[f].any(1));f=f[fi];mat=mat[fi]
  used=np.zeros(len(v),bool);used[f]=True;ids=np.flatnonzero(used); r=np.cumsum(used,dtype=np.int32)-1
  fn='head.npz' if tag=='D02' else 'body%02d.npz'%len(data['mesh'])
  np.savez(W/fn,v=v[ids],f=r[f],mat=mat,names=np.array(names),ids=ids.astype('i'),fi=fi.astype('i'),matrix=M,name=o.name)
  meta['file']=fn
  del v,f,mat,used,fi,r
 if geo:
  mats=set(m for o in s.objects if o.type=='MESH' for m in o.data.materials if m)
  (A/'records'/(tag+'_nodes.json')).write_text(json.dumps({m.name:graph(m.node_tree) for m in mats},ensure_ascii=False))
  data['images']={i.name:[list(i.size),i.colorspace_settings.name,i.packed_file.size] for i in bpy.data.images if i.packed_file}
 for frame in range(s.frame_start,s.frame_end+1):
  s.frame_set(frame)
  o=s.camera;data.setdefault('shots',{})[frame]=dict(name=o.name,m=conv(o.matrix_world),**info(o.data,'type ortho_scale lens shift_x shift_y clip_start clip_end'))
 (A/'records'/(tag+'.json')).write_text(json.dumps(data,indent=1,ensure_ascii=False))
if __name__=='__main__':
 bpy.ops.wm.open_mainfile(filepath=str(D),load_ui=False,use_scripts=False)
 probe(bpy.data.scenes['D02   |   Chin transition'],'D02')
 bpy.ops.wm.open_mainfile(filepath=str(B),load_ui=False,use_scripts=False)
 probe(bpy.data.scenes['01  全身 · Live2D 材质'],'C26B')
 for num in ['02','03','04']:probe(next(s for s in bpy.data.scenes if s.name.startswith(num)),'C26B_'+num,False)
 print('devices',bpy.context.preferences.addons['cycles'].preferences.get_devices_for_type('METAL'))
