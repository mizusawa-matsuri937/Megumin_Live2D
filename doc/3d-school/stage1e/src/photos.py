"""Native Cycles views, always from a reopened master. The .blend stays unchanged."""
from pathlib import Path
from mathutils import Vector
from hashlib import sha256
import bpy,sys,math,json
args=sys.argv[sys.argv.index('--')+1:]
label=args[0]
quick='--quick' in args
D=Path(__file__).resolve().parents[1]
dest=D/('work/photos' if quick else 'proof/native')/label
dest.mkdir(exist_ok=True,parents=True)
s=bpy.context.scene;source=Path(bpy.data.filepath)
result={'sha256':sha256(source.read_bytes()).hexdigest(),'views':{},'packed':sum(bool(x.packed_file) for x in bpy.data.images),
        'unpacked':[x.name for x in bpy.data.images if x.source=='FILE' and not x.packed_file],'linked':[x.name for x in bpy.data.libraries]}
assert result['packed']==5 and not result['unpacked'] and not result['linked']
def render(name,record):
    s.render.filepath=str(dest/(name+'.png'))
    bpy.ops.render.render(write_still=True)
    record.update(pos=list(s.camera.location),angles=list(s.camera.rotation_euler),
                  type=s.camera.data.type,scale=s.camera.data.ortho_scale if s.camera.data.type=='ORTHO' else s.camera.data.lens,
                  resolution=[s.render.resolution_x,s.render.resolution_y])
    result['views'][name]=record
if not quick and label=='1E':
    for f in range(1,8):
        s.frame_set(f)
        assert s.camera.name.startswith('%02d_'%f)
        render(s.camera.name,dict(frame=f))
s.frame_set(1)
s.timeline_markers.clear()
o=s.camera.copy();o.data=s.camera.data.copy();s.collection.objects.link(o);s.camera=o
s.render.resolution_x=s.render.resolution_y=940 if quick else 1920
s.render.resolution_percentage=100
o.data.sensor_fit='VERTICAL';o.data.sensor_height=24
if quick:s.cycles.samples=4
def pose(yaw=0,pitch=0,style='head',mm=0):
    x,z=map(math.radians,[yaw,pitch])
    crown=style=='hat'
    for ob in s.objects:
        if ob.get('piece')=='hat':ob.hide_render=not crown
        if ob.get('piece')=='hair':ob.hide_render=style=='bare'
    span=.762 if crown else .376
    center=Vector((0,-.032,1.297 if crown else 1.35))
    dist=span*mm/24 if mm else 4.
    o.location=center+dist*Vector((math.sin(x)*math.cos(z),-math.cos(x)*math.cos(z),math.sin(z)))
    o.rotation_euler=(center-o.location).to_track_quat('-Z','Y').to_euler()
    o.data.type='PERSP' if mm else 'ORTHO'
    if mm:o.data.lens=mm
    else:o.data.ortho_scale=span
    name=f'{style}_{yaw}_{pitch}'+(f'_{mm}mm' if mm else '')
    render(name,dict(yaw=yaw,pitch=pitch,style=style))
if quick:
    for v in [(0,0),(45,0),(60,0),(75,0),(90,0),(0,25),(45,15),(0,35)]:pose(*v)
else:
    for v in [(0,0),(-45,0),(45,0),(60,0),(75,0),(90,0),(-90,0),(0,15),(0,25),(0,35),(45,15),(60,25),(0,0,'hat'),(45,0,'hat'),(0,0,'bare'),(90,0,'bare')]:pose(*v)
    if label=='1E':
        for yaw,pitch in [(-21.5,7),(39,18.5),(-52.5,28),(67.5,-11),(-83,12.5),(98,-5)]:pose(yaw,pitch,'head',85)
assert sha256(source.read_bytes()).hexdigest()==result['sha256']
(dest/'cameras.json').write_text(json.dumps(result,ensure_ascii=False,indent=1))
