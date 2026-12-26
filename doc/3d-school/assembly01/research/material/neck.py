"""Optional neck-only study for the independent assembled scene.

Call apply_neck(bpy) after both source meshes have been placed. This function
edits only the shader group in memory. It never opens, writes or renders a file.
It is intentionally usable on a source-layout assembly *copy* only.
"""


def apply_neck(bpy, diffuse=0.40, emission=0.50, distance=0.021, roughness=0.66):
    group = bpy.data.node_groups['C26B · neck']
    ng = group.nodes
    contact = ng['Complexion · Contact']
    mixed = ng['Complexion · Soft fit end']
    scatter = ng['Complexion · Scattered light']
    bsdf = ng['Complexion · Silk skin · 颈部']
    assert contact.type == 'AMBIENT_OCCLUSION'
    assert mixed.type == 'MIX_RGB' and mixed.blend_type == 'MIX'
    assert scatter.operation == 'MULTIPLY'
    assert bsdf.type == 'BSDF_PRINCIPLED'
    assert mixed.inputs[1].links[0].from_node.name == 'Complexion · Edge warmth'
    assert not scatter.inputs[1].is_linked and not bsdf.inputs['Emission Strength'].is_linked
    end = mixed.inputs[0]
    for link in list(end.links):
        assert link.from_node.name == 'Complexion · Fade at fit end'
        group.links.remove(link)
    # The former cap brightener is unnecessary once covered by the chin.
    # Its independent anti-outline branch remains intact.
    end.default_value = 0.0
    contact.inputs['Distance'].default_value = distance
    contact.only_local = False
    scatter.inputs[1].default_value = (diffuse,)*3
    bsdf.inputs['Emission Strength'].default_value = emission
    bsdf.inputs['Roughness'].default_value = roughness
    return dict(group=group.name, cap_tint=0.0, diffuse=diffuse, emission=emission,
                distance=distance, only_local=contact.only_local, roughness=roughness)
