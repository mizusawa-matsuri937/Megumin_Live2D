"""Render the seven locked views and extra editorial stills from the opened master, without saving it."""
import bpy,math,json
from pathlib import Path
from mathutils import Vector
from hashlib import sha256
d=Path(__file__).resolve().parents[1]
p=d/'proof'/'cycles'
p.mkdir(parents=True,exist_ok=True)
s=bpy.context.scene
path=Path(bpy.data.filepath)
assert path.parent==d and s.render.engine=='CYCLES'
out={'sha256':sha256(path.read_bytes()).hexdigest(),'resolution':[s.render.resolution_x,s.render.resolution_y],'views':{},
     'metadata_paths':sorted(set(Path(x).name for x in bpy.utils.blend_paths(absolute=True,packed=False))),
     'unpacked_images':[im.name for im in bpy.data.images if im.source=='FILE' and not im.packed_file],
     'packed_files':sum(bool(im.packed_file) for im in bpy.data.images),'linked_libraries':[lib.name for lib in bpy.data.libraries]}
assert not out['linked_libraries'] and not out['unpacked_images']
def capture(label):
    s.render.filepath=str(p/(label+'.png'))
    bpy.ops.render.render(write_still=True)
    o=s.camera
    out['views'][label]=dict(position=list(o.location),rotation=list(o.rotation_euler),type=o.data.type,scale=o.data.ortho_scale if o.data.type=='ORTHO' else o.data.lens)
for f in range(1,8):
    s.frame_set(f)
    cam=s.camera
    assert cam.name.startswith('%02d_'%f) and not cam.data.show_background_images
    capture(cam.name)
s.frame_set(1)
o=s.camera.copy()
o.data=s.camera.data.copy()
s.collection.objects.link(o)
s.camera=o
s.timeline_markers.clear()
def orbit(yaw,z,span):
    a=math.radians(yaw)
    o.location=(4*math.sin(a),-4*math.cos(a),z)
    o.rotation_euler=(Vector((0,0,z))-o.location).to_track_quat('-Z','Y').to_euler()
    o.data.ortho_scale=span
for yaw in [45,-45]:
    orbit(yaw,.82,1.8)
    capture('angle'+str(yaw))
for yaw in [0,-32]:
    orbit(yaw,1.24,.955)
    capture('bust'+str(yaw))
for ob in s.objects:
    if ob.get('piece')=='hat':ob.hide_render=True
for yaw in [0,40,145]:
    orbit(yaw,1.266,.57)
    capture('hair'+str(yaw))
(d/'review'/'cameras.json').write_text(json.dumps(out,indent=2))
