"""Continuous material boundaries on preserved triangles. The source region id remains on the mesh."""
from pathlib import Path
import numpy as np,bpy,os
W=Path(os.environ['C25B_TMP'])
def shared(m):
 key=m['c25b_kind']
 t=m.node_tree
 group=bpy.data.node_groups.new('C25B  ·  '+key,'ShaderNodeTree')
 group.interface.new_socket(name='Surface',in_out='OUTPUT',socket_type='NodeSocketShader')
 nodes={}
 for src in t.nodes:
  if src.type=='OUTPUT_MATERIAL':
   dst=group.nodes.new('NodeGroupOutput')
  else:dst=group.nodes.new(src.bl_idname)
  nodes[src.name]=dst
  dst.label=src.label;dst.location=src.location;dst.width=src.width
  for a in ('operation','distribution','subsurface_method','blend_type','samples','interpolation_type','use_clamp','only_local','inside'):
   if hasattr(src,a) and hasattr(dst,a):setattr(dst,a,getattr(src,a))
  if src.type=='OUTPUT_MATERIAL':continue
  for i,sp in enumerate(src.inputs):
   if hasattr(sp,'default_value'):dst.inputs[i].default_value=sp.default_value
  if src.type=='RGB':dst.outputs[0].default_value=src.outputs[0].default_value
 for e in t.links:
  a=e.from_node;b=e.to_node
  group.links.new(nodes[a.name].outputs[list(a.outputs).index(e.from_socket)],nodes[b.name].inputs[list(b.inputs).index(e.to_socket)])
 t.nodes.clear()
 q=t.nodes.new('ShaderNodeGroup');q.node_tree=group;q.location=(-225,150);q.label=m.name
 end=t.nodes.new('ShaderNodeOutputMaterial');end.location=(150,150)
 t.links.new(q.outputs[0],end.inputs[0])
 return group
def combine(a,b,first,second):
 m=bpy.data.materials.new('C25B  ·  '+a+' / '+b);m.use_nodes=True
 t=m.node_tree;t.nodes.clear();L=t.links.new
 def node(name,x,y):
  q=t.nodes.new('ShaderNode'+name);q.location=(x,y);return q
 attr=node('Attribute',-641,385);attr.attribute_name='Dye blend'
 curve=node('MapRange',-338,426);curve.interpolation_type='SMOOTHSTEP'
 curve.inputs['From Min'].default_value=.31;curve.inputs['From Max'].default_value=.69
 L(attr.outputs['Fac'],curve.inputs[0])
 mix=node('MixShader',156,264)
 L(curve.outputs[0],mix.inputs[0])
 for i,g in enumerate([first,second]):
  gn=node('Group',-178,42-150*i);gn.node_tree=g;L(gn.outputs[0],mix.inputs[i+1])
 end=node('OutputMaterial',480,258);L(mix.outputs[0],end.inputs[0])
 return m
def apply(me,keys,z):
 spec=np.load(W/'mix.npz')
 weight=np.zeros((len(me.polygons),3),'f');weight[spec['ids']]=spec['weights']
 a=me.attributes.new('Dye blend','FLOAT','CORNER');a.data.foreach_set('value',weight.ravel())
 a=me.attributes.new('Uniform region','INT','FACE');a.data.foreach_set('value',np.ascontiguousarray(z,'i'))
 base=list(me.materials)
 groups={i:shared(base[i]) for i in np.unique(spec['pairs'])}
 for i,j in spec['pairs']:
  m=combine(keys[i],keys[j],groups[i],groups[j])
  m.diffuse_color=(np.array(base[i].diffuse_color)+np.array(base[j].diffuse_color))*.5
  me.materials.append(m)
 me.polygons.foreach_set('material_index',spec['assigned'].astype('i'))
 me.update()
 print('Shade transitions',len(spec['ids']),len(groups),len(spec['pairs']),flush=True)
 n=np.load(W/'normals.npy')
 assert len(n)==len(me.vertices)
 me.normals_split_custom_set_from_vertices(n.tolist());me.update()
 print('Shading normals installed',me.has_custom_normals,flush=True)

