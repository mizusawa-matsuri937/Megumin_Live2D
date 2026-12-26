"""C2-4 H02-S material modifier. Call only on the assembly copy in Blender 5.3.
No bpy import, file writes, object/camera changes or edits to image pixels.
"""
from pathlib import Path
import json
PARAMS=json.loads(Path(__file__).with_name("parameters.json").read_text())
PREFIX="C2-4 | "
def linked(socket):
    return socket.links[0].from_socket if socket.is_linked else None

def apply_hand_response(material, blend=0.625):
    """Set up one H02-S Principled material; subsequent calls only update the colour weight.
    The original H02-S GLB input must already have its Base Color and Roughness links.
    A value of 0 targets C01 neck/leg mean, 1 D02 neutral facial base. Returns the BSDF.
    """
    blend=float(blend)
    if not (0. <= blend <= 1.):
        raise ValueError("blend must lie in [0,1]")
    t=material.node_tree
    if t is None:raise ValueError("Need a material with nodes")
    nodes=t.nodes
    pbs=[n for n in nodes if n.type=='BSDF_PRINCIPLED']
    if len(pbs)!=1:raise ValueError("Expected the single Principled BSDF of the hand")
    bs=pbs[0]
    ctrl=nodes.get(PREFIX+'D02 weight')
    if ctrl:
        ctrl.outputs[0].default_value=blend
        return bs
    base=linked(bs.inputs['Base Color'])
    rough=linked(bs.inputs['Roughness'])
    normal=linked(bs.inputs['Normal'])
    if not base or not rough:raise ValueError("Missing original Base Color or Roughness link")
    # Keep source nodes visible and move the new response to their right.
    l=t.links.new
    def replace(a,b):
        for k in list(b.links):t.links.remove(k)
        l(a,b)
    def make(kind,name,x,y,operation=None):
        n=nodes.new(kind)
        n.name=PREFIX+name;n.label=n.name
        if operation:n.operation=operation
        n.location=(ox+x,oy+y);n.width=190
        return n
    ox,oy=map(float,bs.location)
    # The glTF importer uses a single output to the right of the principal node.
    bs.location.x=ox+1270
    for n in nodes:
        if n.type=='OUTPUT_MATERIAL':n.location.x=ox+1620
    q=PARAMS
    ctrl=make('ShaderNodeValue','D02 weight',0,430)
    ctrl.outputs[0].default_value=blend
    delta=make('ShaderNodeVectorMath','Skin balance',245,440,'MULTIPLY_ADD')
    l(ctrl.outputs[0],delta.inputs[0])
    delta.inputs[1].default_value=tuple(x-y for x,y in zip(q['add_at_1'],q['add_at_0']))
    delta.inputs[2].default_value=q['add_at_0']
    gain=make('ShaderNodeVectorMath','Skin tint',500,230,'MULTIPLY_ADD')
    l(base,gain.inputs[0]);gain.inputs[1].default_value=q['gain']
    l(delta.outputs[0],gain.inputs[2])
    clamp=make('ShaderNodeVectorMath','Guard highlights',750,230,'MINIMUM')
    l(gain.outputs[0],clamp.inputs[0]);clamp.inputs[1].default_value=(1.,1.,1.)
    diffuse=make('ShaderNodeVectorMath','Skin diffuse',1000,230,'SCALE')
    l(clamp.outputs[0],diffuse.inputs[0]);diffuse.inputs['Scale'].default_value=q['base_scale']
    replace(diffuse.outputs[0],bs.inputs['Base Color'])
    replace(clamp.outputs[0],bs.inputs['Emission Color'])
    adjust=make('ShaderNodeMath','Roughness response',480,-235,'MULTIPLY_ADD')
    l(rough,adjust.inputs[0]);adjust.inputs[1].default_value=q['roughness_scale']
    adjust.inputs[2].default_value=q['roughness_add']
    clip=make('ShaderNodeClamp','Roughness limits',750,-240)
    l(adjust.outputs[0],clip.inputs['Value'])
    clip.inputs['Min'].default_value,clip.inputs['Max'].default_value=q['roughness_bounds']
    replace(clip.outputs[0],bs.inputs['Roughness'])
    for key,param in (('Emission Strength','emission_strength'),('Metallic','metallic'),
                      ('Specular IOR Level','specular'),('IOR','ior')):
        inp=bs.inputs[key]
        for k in list(inp.links):t.links.remove(k)
        inp.default_value=q[param]
    if normal and normal.node.type=='NORMAL_MAP':
        normal.node.inputs['Strength'].default_value=q['normal_strength']
    return bs

