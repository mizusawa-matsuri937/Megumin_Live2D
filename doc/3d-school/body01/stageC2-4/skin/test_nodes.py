"""Exercise Blender node wiring in an empty unsaved scene; no body, head or render."""
import sys,json
from pathlib import Path
import bpy
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from skin_nodes import apply_hand_response,linked,PREFIX,PARAMS
bpy.ops.wm.read_factory_settings(use_empty=True)
assert not bpy.data.objects
material=bpy.data.materials.new('Temporary mock PBR')
material.use_nodes=True
tree=material.node_tree
bs=next(n for n in tree.nodes if n.type=='BSDF_PRINCIPLED')
node=tree.nodes.new
link=tree.links.new
colour=node('ShaderNodeTexImage');mr=node('ShaderNodeTexImage')
channels=node('ShaderNodeSeparateColor')
link(mr.outputs['Color'],channels.inputs[0])
nmap=node('ShaderNodeNormalMap')
link(colour.outputs[0],bs.inputs['Base Color'])
link(channels.outputs[1],bs.inputs['Roughness'])
link(channels.outputs[2],bs.inputs['Metallic'])
link(nmap.outputs[0],bs.inputs['Normal'])
assert bs==apply_hand_response(material)
assert all(l.is_valid for l in tree.links)
assert linked(bs.inputs['Base Color']).node.operation=='SCALE'
assert linked(bs.inputs['Emission Color']).node.operation=='MINIMUM'
assert linked(bs.inputs['Roughness']).node.type=='CLAMP'
assert not bs.inputs['Metallic'].is_linked and bs.inputs['Metallic'].default_value==0.
assert linked(bs.inputs['Normal']).node==nmap
assert abs(nmap.inputs['Strength'].default_value-.22)<1e-5
assert linked(tree.nodes[PREFIX+'Skin tint'].inputs[0]).node==colour
assert linked(tree.nodes[PREFIX+'Roughness response'].inputs[0])==channels.outputs[1]
assert {(l.from_socket.node.type,l.to_socket.node.type) for l in tree.links if l.from_socket.node==bs}=={('BSDF_PRINCIPLED','OUTPUT_MATERIAL')}
def approx(x,y):assert abs(x-y)<1e-6,(x,y)
for k,v in (('Emission Strength',.30),('Specular IOR Level',.12),('IOR',1.5)):approx(bs.inputs[k].default_value,v)
def check(weight,desired):
    n=tree.nodes[PREFIX+'Skin balance']
    u=linked(n.inputs[0]).default_value
    approx(u,weight)
    for a,b,c in zip(n.inputs[1].default_value,n.inputs[2].default_value,PARAMS[desired]):
        approx(a*u+b,c)
check(.625,'add')
count=(len(tree.nodes),len(tree.links))
for w,d in ((0.,'add_at_0'),(1.,'add_at_1'),(.625,'add')):
    apply_hand_response(material,w)
    check(w,d)
    assert (len(tree.nodes),len(tree.links))==count
for bad in (-1.,1.5):
    try:apply_hand_response(material,bad)
    except ValueError:pass
    else:raise AssertionError(bad)
print('Node test passed',bpy.app.version_string,'nodes, links',count,flush=True)

