"""Upper-uniform swatches for the C2-4 Cycles rig. No UV or camera dependencies.
Call make(kind) in Blender. Each name has a single local material per palette revision.
"""
import hashlib
import bpy

# Nominal sRGB palette. Gains and fill are linear scene values.
# name, sRGB, diffuse gain, fill, roughness, specular IOR, sheen, diffuse roughness, metallic
PALETTE={
    "shirt":       ("上衣",     "F1C7CD", .728,.117,.79,.087,.045,.55,0.),
    "collar":      ("翻领",     "F0C7CD", .729,.120,.73,.104,.037,.47,0.),
    "collar_inner":("领内",     "C798A6", .757,.116,.80,.076,.037,.56,0.),
    "tie":         ("领带",     "AF3934", .729,.095,.65,.116,.033,.34,0.),
    "stripe":      ("斜纹",     "EC9C78", .744,.099,.65,.116,.033,.34,0.),
    "shawl":       ("披肩",     "EDBF79", .734,.113,.78,.088,.059,.52,0.),
    "shawl_fold":  ("披肩里折", "DAA563", .740,.109,.79,.081,.055,.54,0.),
    "braid":       ("编绳",     "BE3D61", .754,.113,.75,.088,.056,.49,0.),
    "braid_alt":   ("编绳次股", "B7385B", .746,.110,.75,.088,.056,.49,0.),
    "ribbon":      ("垂带",     "BE3D61", .738,.118,.68,.108,.050,.41,0.),
    "gold":        ("圆扣",     "EAB375", .858,.012,.201,.42,0.,.08,.38),
    "gold_rim":    ("圆扣包边", "BB8440", .880,.017,.294,.44,0.,.11,.67),
    "coat":        ("外套",     "504A4E", .740,.121,.83,.050,.060,.57,0.),
}

def linear(hexcode):
    def dec(b):
        s=b/255.
        return (s/12.92 if s<=.04045 else ((s+.055)/1.055)**2.4)
    return tuple(dec(c) for c in bytes.fromhex(hexcode.lstrip('#')))

def _create(kind, settings, fingerprint):
    label,hexcode,k,fill,r,sp,sh,diff,metal=settings
    c=linear(hexcode)
    m=bpy.data.materials.new("C25  ·  "+label+"  |  "+kind)
    m.use_nodes=True
    m.diffuse_color=(*c,1.)
    m.roughness=r
    m.metallic=metal
    m['c25_kind']=kind
    m['c25_srgb']="#"+hexcode
    m['c25_palette']=fingerprint
    m['c25_diffuse_gain']=k
    m['c25_fill']=fill
    tree=m.node_tree
    bs=next(n for n in tree.nodes if n.type=='BSDF_PRINCIPLED')
    out=next(n for n in tree.nodes if n.type=='OUTPUT_MATERIAL')
    bs.location=(130,300)
    out.location=(530,300)
    bs.label=label+" · "+("金属" if metal else "织物")
    ink=tree.nodes.new('ShaderNodeRGB')
    ink.name="C25 Original Colour"
    ink.label=label+" · #"+hexcode
    ink.location=(-500,315)
    ink.outputs[0].default_value=(*c,1.)
    base=tree.nodes.new('ShaderNodeVectorMath')
    base.name="C25 Diffuse Balance"
    base.operation='SCALE'
    base.inputs['Scale'].default_value=k
    base.label="线性反射率"
    base.location=(-195,315)
    tree.links.new(ink.outputs[0],base.inputs[0])
    tree.links.new(base.outputs[0],bs.inputs['Base Color'])
    tree.links.new(ink.outputs[0],bs.inputs['Emission Color'])
    for name,value in (
        ('Metallic',metal),('Roughness',r),('IOR',1.5),
        ('Specular IOR Level',sp),('Diffuse Roughness',diff),
        ('Sheen Weight',sh),('Sheen Roughness',.72),('Coat Weight',0.),
        ('Emission Strength',fill)):
        bs.inputs[name].default_value=value
    # Same underlying dye for the cloth and fibre sheen. No baked shadow mask.
    if sh:tree.links.new(ink.outputs[0],bs.inputs['Sheen Tint'])
    return m

_CACHE={}
def make(kind):
    """Return a cached material only. Does not assign it or touch the active scene."""
    settings=PALETTE[kind]
    fp=hashlib.sha256(repr(("C25-fabric-v1",kind,settings)).encode('utf8')).hexdigest()[:16]
    key=(kind,fp)
    m=_CACHE.get(key)
    try:
        if m and m.get('c25_palette')==fp and m.get('c25_kind')==kind and m.library is None:
            return m
    except ReferenceError:
        pass
    # An open_mainfile() invalidates RNA references. Reuse a genuine saved copy.
    found=next((x for x in bpy.data.materials if x.library is None and
                x.get('c25_kind')==kind and x.get('c25_palette')==fp),None)
    if found is None:found=_create(kind,settings,fp)
    _CACHE[key]=found
    return found

