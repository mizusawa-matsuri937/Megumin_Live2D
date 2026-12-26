"""Optional second albedo swatch for the ear-side part of the distance band.
The same face mask is reused. No camera dependence or additional surface attributes.
"""
def ear_tint(bpy, tint=(.425,.148,.117), transition=(.970,.995)):
    ng=bpy.data.node_groups['C26B · neck']
    group=ng.nodes
    neck=group['Complexion · Neck end']
    mix=group['Complexion · Soft fit end']
    assert neck.type=='SEPXYZ' and mix.type=='MIX_RGB'
    assert mix.inputs[0].links[0].from_node.name=='A01 · Jaw continuity'
    name='A02 · Ear transition';name2='A02 · Matched skin'
    amount=group.get(name) or group.new('ShaderNodeMapRange')
    amount.name=name;amount.label='A02 · 颏底至耳后';amount.interpolation_type='SMOOTHERSTEP';amount.clamp=True
    amount.location=(mix.location.x-510,mix.location.y-550)
    amount.inputs[1].default_value,amount.inputs[2].default_value=transition
    amount.inputs[3].default_value=0.;amount.inputs[4].default_value=1.
    palette=group.get(name2) or group.new('ShaderNodeMixRGB')
    palette.name=name2;palette.label='A02 · 颏底与耳后的肤色'
    palette.location=(mix.location.x-245,mix.location.y-550)
    palette.blend_type='MIX'
    palette.inputs[1].default_value=tuple(mix.inputs[2].default_value)
    palette.inputs[2].default_value=tuple(tint)+(1.,)
    for inp,out in ((amount.inputs[0],neck.outputs[2]),(palette.inputs[0],amount.outputs[0]),(mix.inputs[2],palette.outputs[0])):
        ng.links.new(out,inp)
    return dict(upper_tint=list(tint),band=list(transition),mask='A01 · Jaw continuity')
