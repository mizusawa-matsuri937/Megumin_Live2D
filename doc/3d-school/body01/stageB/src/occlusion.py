"""Same D02, cameras and body in all views. Use the phase A proxy as a Cycles holdout to respect real hair depth."""
import bpy,sys
from pathlib import Path
D=Path(__file__).resolve().parents[1]
assert Path(bpy.data.filepath).name=='D02_Scale_AB.blend'
s=next(s for s in bpy.data.scenes if s.name.startswith('Study A'))
bpy.context.window.scene=s
head,=[o for o in s.objects if o.type=='MESH' and 'D02' in o.name]
view=bpy.context.view_layer
for col in view.layer_collection.children:
    if 'D02' not in col.name and any(o.type in ('MESH','CURVE') for o in col.collection.objects):
        col.holdout=True
        print('Proxy occlusion',col.name)
assert head.visible_get() and not head.holdout_get()
assert next(o for o in s.objects if 'Throat' in o.name).holdout_get()
for name in sys.argv[sys.argv.index('--')+1:]:
    mark=next(m for m in s.timeline_markers if m.name==name)
    s.frame_set(mark.frame)
    bpy.context.view_layer.update()
    assert s.camera==mark.camera
    s.render.resolution_percentage=100
    s.render.image_settings.file_format='PNG'
    path=D/'guide'/(name+'_D02_depth.png')
    if path.exists():continue
    s.render.film_transparent=True;s.render.image_settings.color_mode='RGBA'
    s.render.resolution_x=1540;s.render.resolution_y=2750;s.cycles.samples=24
    s.render.filepath=str(path)
    bpy.ops.render.render(write_still=True,scene=s.name)

