"""F01 node details shared by the real body and close-up camera stage."""
import bpy, numpy as np
def shape_group():
 name='F01 · 甲面与边缘'
 if name in bpy.data.node_groups:return bpy.data.node_groups[name]
 g=bpy.data.node_groups.new(name,'ShaderNodeTree')
 g.interface.new_socket(name='底色',in_out='INPUT',socket_type='NodeSocketColor')
 g.interface.new_socket(name='颜色',in_out='OUTPUT',socket_type='NodeSocketColor')
 ns=g.nodes;link=g.links.new
 def node(typ,x,y):
  a=ns.new(typ);a.location=(x,y);return a
 entry=node('NodeGroupInput',450,320)
 dest=node('NodeGroupOutput',1430,300)
 def attach(v,a):
  if isinstance(v,(float,int)):a.default_value=v
  else:link(v,a)
 def math(op,v,w,x,y):
  a=node('ShaderNodeMath',x,y);a.operation=op
  attach(v,a.inputs[0]);attach(w,a.inputs[1]);return a.outputs[0]
 def ramp(src,start,end,x,y):
  a=node('ShaderNodeMapRange',x,y);a.interpolation_type='SMOOTHSTEP';a.clamp=True
  link(src,a.inputs[0]);a.inputs[1].default_value=start;a.inputs[2].default_value=end
  return a.outputs[0]
 attr=node('ShaderNodeAttribute',-1350,70);attr.attribute_name='F01 parameter'
 parts=node('ShaderNodeSeparateXYZ',-1150,80);link(attr.outputs['Vector'],parts.inputs[0])
 h,u,gate=parts.outputs[:]
 def norm(a,y):return math('POWER',math('ABSOLUTE',a,0,-950,y),2.71,-775,y)
 r=math('POWER',math('ADD',norm(h,330),norm(u,120),-585,300),1/2.71,-408,300)
 inside=ramp(r,1.045,.877,-185,336)
 border=ramp(math('ABSOLUTE',math('SUBTRACT',r,.992,-218,-34),0,-45,-34),.094,.006,137,-34)
 lip=ramp(math('ABSOLUTE',math('ADD',u,.715,-218,-348),0,-45,-348),.202,.0,137,-348)
 value=entry.outputs[0]
 for j,(a,color,factor) in enumerate([(inside,(1.137,1.084,1.076,1),.41),(border,(.71,.48,.387,1),.415),(math('MULTIPLY',inside,lip,348,-344),(1.25,1.284,1.268,1),.285)]):
  w=math('MULTIPLY',math('MULTIPLY',a,gate,544,30-230*j),factor,730,30-230*j)
  m=node('ShaderNodeMixRGB',900+165*j,308-50*j);m.blend_type='MULTIPLY'
  link(w,m.inputs[0]);link(value,m.inputs[1]);m.inputs[2].default_value=color;value=m.outputs[0]
 link(value,dest.inputs[0]);return g
def mix_detail(mat,src):
 t=mat.node_tree;links=t.links;ends=[q.to_socket for q in src.links]
 assert ends
 n=t.nodes.new('ShaderNodeGroup');n.node_tree=shape_group();n.name=n.label='F01 · 趾甲'
 n.location=(src.node.location.x+60,src.node.location.y+355)
 links.new(src,n.inputs[0])
 for dest in ends:links.new(n.outputs[0],dest)
def studio_material(mat):
 # Route the continuously evaluated border to both the diffuse and the camera fill.
 t=mat.node_tree;bs=t.nodes.get('Principled BSDF')
 ramp=next(n for n in t.nodes if n.type=='VALTORGB')
 for slot in ('Base Color','Emission Color'):t.links.new(ramp.outputs[0],bs.inputs[slot])
 # Remove the unused older per-vertex paint branch.
 for a in list(t.nodes):
  if a.type in {'MIX_RGB','ATTRIBUTE'} or (a.type=='SEPXYZ' and a.location.y>0):t.nodes.remove(a)
 mix_detail(mat,ramp.outputs[0])
def wire(ob):
 """Quad corner coordinates, with no false diagonal lines on triangulated render primitives."""
 m=ob.data;uv=m.uv_layers.new(name='F01 wire',do_init=False)
 a=np.tile(np.array([[0,0],[1,0],[1,1],[0,1]],'f'),(len(m.polygons),1))
 assert len(a)==len(m.loops);uv.uv.foreach_set('vector',a.ravel())
 mat=bpy.data.materials.new('F01 · 四边面检查');mat.use_nodes=True;t=mat.node_tree
 n=t.nodes;link=t.links.new;p=n.get('Principled BSDF')
 p.inputs['Roughness'].default_value=.89;p.inputs['Specular IOR Level'].default_value=.06
 inp=n.new('ShaderNodeUVMap');inp.uv_map=uv.name;sep=n.new('ShaderNodeSeparateXYZ');link(inp.outputs[0],sep.inputs[0])
 def band(src):
  a=n.new('ShaderNodeMath');a.operation='SUBTRACT';link(src,a.inputs[0]);a.inputs[1].default_value=.5
  b=n.new('ShaderNodeMath');b.operation='ABSOLUTE';link(a.outputs[0],b.inputs[0]);return b.outputs[0]
 m0=n.new('ShaderNodeMath');m0.operation='MAXIMUM'
 for j in range(2):link(band(sep.outputs[j]),m0.inputs[j])
 r=n.new('ShaderNodeValToRGB');link(m0.outputs[0],r.inputs[0])
 for a,v,c in zip(r.color_ramp.elements,[.431,.486],[(.504,.582,.62,1),(.020,.063,.091,1)]):
  a.position=v;a.color=c
 for slot in ['Base Color','Emission Color']:link(r.outputs[0],p.inputs[slot])
 p.inputs['Emission Strength'].default_value=.15
 ob.data.materials[0]=mat
