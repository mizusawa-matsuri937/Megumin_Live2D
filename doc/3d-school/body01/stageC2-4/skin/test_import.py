"""Verify response links on a copied imported hand material. No save or render."""
import bpy,sys,hashlib
from pathlib import Path
sys.dont_write_bytecode=True
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D))
from skin_nodes import apply_hand_response,linked,PREFIX
path=D.parents[1]/'stageC2-3b/model/H02-S.glb'
def digest():
    with path.open('rb') as f:return hashlib.sha256(f.read()).hexdigest()
expected='22eb46617dcd7c7d02cda3c0ccd936c624d0f082215892bedeec1b92ce5835e5'
assert digest()==expected
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=str(path),import_pack_images=True,merge_vertices=False)
obj,=[o for o in bpy.context.scene.objects if o.type=='MESH']
assert len(obj.data.polygons)==4915652
m=obj.data.materials[0]
src=next(n for n in m.node_tree.nodes if n.type=='BSDF_PRINCIPLED')
assert linked(src.inputs['Metallic'])
copy=m.copy()
bs=apply_hand_response(copy)
bs2=apply_hand_response(copy)
assert bs==bs2 and bs!=src
assert linked(src.inputs['Metallic']) and not linked(bs.inputs['Metallic'])
assert linked(bs.inputs['Normal']).node.type=='NORMAL_MAP'
assert abs(linked(bs.inputs['Normal']).node.inputs['Strength'].default_value-.22)<1e-6
assert all(l.is_valid for l in copy.node_tree.links)
assert linked(copy.node_tree.nodes[PREFIX+'Skin tint'].inputs[0]).node.image==linked(src.inputs['Base Color']).node.image
assert linked(copy.node_tree.nodes[PREFIX+'Roughness response'].inputs[0]).name==linked(src.inputs['Roughness']).name
assert all(i.image.packed_file and tuple(i.image.size)==(4096,4096) for i in copy.node_tree.nodes if i.type=='TEX_IMAGE')
assert digest()==expected
print('GLB import check passed',bpy.app.version_string,len(obj.data.polygons),'faces',len(copy.node_tree.nodes),'nodes',len(copy.node_tree.links),'links, original preserved')

