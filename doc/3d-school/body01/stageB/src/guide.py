"""Render independent head/measurement views from the phase A copy.
The head is read-only. No Blender data is saved or exported."""
import bpy,sys
from pathlib import Path
D=Path(__file__).resolve().parents[1]
assert Path(bpy.data.filepath).name=='D02_Scale_AB.blend'
s=next(s for s in bpy.data.scenes if s.name.startswith('Study A'))
bpy.context.window.scene=s
head,=[o for o in s.objects if o.type=='MESH' and 'D02' in o.name]
material_obj=[o for o in s.objects if o.type in ('MESH','CURVE') and o!=head]
assert len(head.data.polygons)==4823456
for name in sys.argv[sys.argv.index('--')+1:]:
    mark=next(m for m in s.timeline_markers if m.name==name)
    s.frame_set(mark.frame)
    bpy.context.view_layer.update()
    assert s.camera==mark.camera
    s.render.resolution_percentage=100
    s.render.image_settings.file_format='PNG'
    for layer in ('uniform','D02'):
        path=D/'guide'/(name+'_'+layer+'.png')
        if path.exists():continue
        if layer=='uniform':
            head.hide_render=True
            for o in material_obj:o.hide_render=False
            s.render.film_transparent=False;s.render.image_settings.color_mode='RGB'
            s.render.resolution_x=924;s.render.resolution_y=1650;s.cycles.samples=10
        else:
            head.hide_render=False
            for o in material_obj:o.hide_render=True
            s.render.film_transparent=True;s.render.image_settings.color_mode='RGBA'
            s.render.resolution_x=1540;s.render.resolution_y=2750;s.cycles.samples=24
        s.render.filepath=str(path)
        bpy.ops.render.render(write_still=True,scene=s.name)

