"""Install the research rig on a scene copied in memory for A01 only.
Precondition: four scene light objects and C26B World with the original node layout.
Configure once before creating any material/clay copies. No file operations beyond reading trial.json.
"""
import json
from pathlib import Path


def setup(scene):
    from mathutils import Matrix
    lights = [obj for obj in scene.objects if obj.type == "LIGHT"]
    assert len(lights) == 4 and len({o.data for o in lights}) == 4
    assert all(o.data.type == 'AREA' and not o.parent and not o.constraints for o in lights)
    params = json.loads(Path(__file__).with_name("trial.json").read_text())
    for o, (name, values) in zip(lights,params["light"].items()):
        o.matrix_world=Matrix(values["m"])
        for k in ('shape','size','size_y','energy','color','normalize','spread','use_shadow'):
            setattr(o.data,k,values[k])
        o.name='A01 | '+name
    w=params['world']['Background']['inputs']
    bg=scene.world.node_tree.nodes['Background']
    bg.inputs[0].default_value=w['0Color']
    bg.inputs[1].default_value=w['1Strength']


def add_lower_panels(scene):
    """Optional two low, downward-facing panels for the transformed D02 rig only.
    Call on a copied A01 scene before sharing lighting with other scenes.
    """
    import bpy
    from mathutils import Matrix
    lights = [obj for obj in scene.objects if obj.type == "LIGHT"]
    assert len(lights)==4, 'Use only with a single four-light D02 rig.'
    params=json.loads(Path(__file__).with_name('extended.json').read_text())
    created=[]
    for key in ('Apron fill','Train fill'):
        vals=params['light'][key]
        lamp=bpy.data.lights.new('A01 | '+key,type='AREA')
        for k in ('shape','size','size_y','energy','color','normalize','spread','use_shadow'):
            setattr(lamp,k,vals[k])
        obj=bpy.data.objects.new(lamp.name,lamp)
        lights[0].users_collection[0].objects.link(obj)
        obj.matrix_world=Matrix(vals['m'])
        created.append(obj)
    return created
