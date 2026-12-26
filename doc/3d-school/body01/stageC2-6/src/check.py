"""Fingerprint the saved body, both sets of materials, light rig and the four scene configurations (Blender)."""
from pathlib import Path
import sys,hashlib,math,json
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
import numpy as np
from c26 import *
folder=Path(os.environ.get('C26_CHECK',str(D/'records')))
folder.mkdir(parents=True,exist_ok=True)
fp=Path(bpy.data.filepath);source=fp.samefile(C)
assert source or fp.samefile(O)
def signature(a):return hashlib.sha256(a).hexdigest()
def js(a):return signature(json.dumps(a,sort_keys=True,default=str).encode())
def attr(seq,field,n,dtype):
 a=np.empty(n*len(seq),dtype)
 seq.foreach_get(field,a)
 if dtype=='f':assert np.isfinite(a).all()
 return signature(a)
def scalar(a):
 if isinstance(a,(str,int,float,bool)):return a
 if hasattr(a,'name'):return a.name
 try:return list(a)
 except TypeError:return str(a)
def graph(t):
 tree={}
 for n in t.nodes:
  e={'type':n.bl_idname,'params':{k:scalar(getattr(n,k)) for k in ('mute','operation','attribute_type','attribute_name','blend_type','space','distribution','uv_map','extension','projection','image','node_tree','interpolation','is_active_output','samples','noise_dimensions','normalize','use_clamp','clamp','mode','data_type','invert') if hasattr(n,k)}}
  for label,sockets in [('inputs',n.inputs),('out',n.outputs)]:
   e[label]=[(p.identifier,scalar(p.default_value)) for p in sockets if hasattr(p,'default_value')]
  if hasattr(n,'color_ramp'):
   e['ramp']=[n.color_ramp.interpolation,[(p.position,list(p.color)) for p in n.color_ramp.elements]]
  tree[n.name]=e
 links=sorted((l.from_node.name,l.from_socket.identifier,l.to_node.name,l.to_socket.identifier) for l in t.links)
 return js([tree,links])
def part(m):
 a={'vertices':len(m.vertices),'faces':len(m.polygons),'positions':attr(m.vertices,'co',3,'f'),'triangles':attr(m.loops,'vertex_index',1,'i'),
   'slots':[x.name for x in m.materials],'material_index':attr(m.polygons,'material_index',1,'i'),'smooth':attr(m.polygons,'use_smooth',1,bool),
   'uv':{l.name:attr(l.data,'uv',2,'f') for l in m.uv_layers},'custom_normals':m.has_custom_normals,
   'corner_normals':attr(m.corner_normals,'vector',3,'f'),'extra':{}}
 assert not m.shape_keys and len(m.loops)==3*len(m.polygons)
 for p in m.attributes:
  if p.name in ('position','material_index') or p.name.startswith('.'):continue
  if p.data_type in ('INT','FLOAT','BOOLEAN'):
   dt={'BOOLEAN':bool,'INT':'i','FLOAT':'f'}[p.data_type]
   a['extra'][p.name]=[p.domain,p.data_type,attr(p.data,'value',1,dt)]
 return a
s=bpy.context.scene
meshes=[o for o in s.objects if o.type=='MESH']
mats={m for o in meshes for m in o.data.materials}
assert len(meshes)==22 and len(bpy.data.meshes)==20 and len(bpy.data.libraries)==0
assert len(bpy.data.actions)==0 and not any(o.type=='ARMATURE' for o in s.objects)
assert not any(o.hide_render or o.modifiers or o.constraints or o.animation_data for o in meshes)
x={'objects':{o.name:[o.data.name,matrix(o)] for o in meshes},
   'meshes':{m.name:part(m) for m in bpy.data.meshes},'shaders':{m.name:[graph(m.node_tree) if m.node_tree else None,list(m.diffuse_color),m.roughness,m.metallic] for m in mats},
   'groups':{g.name:graph(g) for g in bpy.data.node_groups if g.bl_idname=='ShaderNodeTree'},
   'packed':{im.name:[list(im.size),im.colorspace_settings.name,signature(im.packed_file.data)] for im in bpy.data.images if im.packed_file},
   'lights':{o.name:[matrix(o),o.data.energy,o.data.size,list(o.data.color)] for o in s.objects if o.type=='LIGHT'},
   'world':graph(s.world.node_tree),'view':[s.view_settings.view_transform,s.view_settings.look,s.view_settings.exposure,s.view_settings.gamma]}
assert len(x['packed'])==6 and all(q[0]==[4096,4096] for q in x['packed'].values()) and len(x['lights'])==4
assert sum(len(o.data.polygons)for o in meshes)==20124870
if source:
 assert digest(C)==H[0]
 write(folder/'C25C_source.json',x)
 print('Source',js(x))
else:
 y=read(folder/'C25C_source.json')
 assert js(x)==js(y),[k for k in x if js(x[k])!=js(y[k])]
 assert len(bpy.data.scenes)==4 and s.name==SCENES[0] and s.frame_current==1
 assert len([o for o in bpy.data.objects if o.type=='MESH'])==22
 assert not [im.name for im in bpy.data.images if im.source=='FILE' and not im.packed_file]
 selected=read(D/'qa/objects.json')
 for item in selected['objects']:
  p=x['meshes'][item['data']]
  assert p['positions']==item['local_pos_sha256'] and p['triangles']==item['faces_sha256']
  assert x['objects'][item['name']]==[item['data'],item['matrix']]
 info={}
 for ix,name in enumerate(SCENES):
  sc=bpy.data.scenes[name];bpy.context.window.scene=sc
  layer=sc.view_layers[0]
  assert layer.material_override==(bpy.data.materials[WHITE] if ix>=2 else None)
  assert all(o in set(sc.objects) and o.visible_get(view_layer=layer) for o in meshes)
  assert [sc.render.resolution_x,sc.render.resolution_y]==dims(ix)
  assert all(sc.objects.get(o.name)==o for o in s.objects if o.type=='LIGHT')
  assert sc.world==s.world and sc.frame_current==frames(ix).start
  assert sc.frame_start==frames(ix).start and sc.frame_end==frames(ix).stop-1
  assert len(sc.timeline_markers)==len(frames(ix))
  for i in list(frames(ix))[::-1]+list(frames(ix)):
   sc.frame_set(i);bpy.context.view_layer.update()
   assert sc.camera.name==nm(i),(name,i,sc.camera.name)
   assert all(matrix(o)==x['objects'][o.name][1] for o in meshes)
  info[name]=dict(frames=[sc.frame_start,sc.frame_end],pixels=dims(ix),camera_switches_checked=len(frames(ix))*2,clay=ix>=2)
 row=dict(blender=bpy.app.version_string,scene=info,source_sha256=H[0],sha256=digest(O),bytes=O.stat().st_size,body_signature=js(x),mesh_objects=len(meshes),shared_mesh_datablocks=len(x['meshes']),instance_triangles=20124870,unique_triangles=sum(y['faces']for y in x['meshes'].values()),materials_in_slots=len(mats),packed_4k=len(x['packed']),libraries=0,actions=0,unchanged=True,geometry_audit_input_match=True)
 write(folder/'reopened.json',row)
 print('Readback verified',row,flush=True)
