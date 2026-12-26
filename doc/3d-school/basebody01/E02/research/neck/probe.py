"""Headless collar-band light test. No Blender asset, external texture or master is loaded."""
from pathlib import Path
import sys, json
import numpy as np
import bpy
from mathutils import Vector

sys.dont_write_bytecode=True
D=Path(__file__).resolve().parent
E=D.parents[1]
sys.path.insert(0,str(E/'src'))
import neck_join as n
bpy.ops.wm.read_factory_settings(use_empty=True)
with np.load(D/'join.npz') as src,np.load(n.SOURCE) as k,np.load(n.SOCKET) as h:
    v=np.vstack([k['body_v'],h['V'],src['bridge_v']]).astype('f')
    t=k['body_f'][src['body_keep']]
    # Omit everything more than 0.008 BU below the crop. The new join itself
    # and all upper-neck surfaces remain in this test at full resolution.
    t=t[v[t,2].min(1)>.916]
    h_f=h['F'][src['neck_keep']]+len(k['body_v'])
    triangles=np.vstack([t,h_f,src['bridge_f']])
    uv=np.vstack([np.zeros((len(t),3,2),'f'),src['neck_uv'],src['bridge_uv']])
ids,faces=np.unique(triangles,return_inverse=True)
faces=faces.reshape(-1,3)
scene=bpy.context.scene
c=scene.collection
m=bpy.data.meshes.new('E02 | 局部过渡带 + 原上颈')
m.from_pydata(v[ids].tolist(),[],faces.tolist())
m.polygons.foreach_set('use_smooth',np.ones(len(faces),bool))
m.update()
assert not m.validate(clean_customdata=False)
a=m.uv_layers.new(name='Neck')
a.data.foreach_set('uv',uv.ravel())
m.update()
stored=np.empty_like(uv)
a.data.foreach_get('uv',stored.ravel())
assert np.array_equal(stored,uv)
o=bpy.data.objects.new('E02 | 接带光照检查',m)
c.objects.link(o)
scene.render.engine='CYCLES'
scene.cycles.device='CPU'
scene.cycles.max_bounces=1
scene.cycles.diffuse_bounces=0
scene.cycles.samples=12
scene.cycles.use_denoising=False
scene.view_settings.view_transform='Standard'
scene.render.resolution_x=1500
scene.render.resolution_y=600
scene.render.resolution_percentage=100
scene.render.image_settings.file_format='PNG'
scene.render.image_settings.color_mode='RGB'
cam=bpy.data.cameras.new('Tangency · Left orthographic')
cam.type='ORTHO'
cam.ortho_scale=.060
camera=bpy.data.objects.new(cam.name,cam)
camera.location=(.042,1.,.936)
camera.rotation_euler=Vector((0.,-1.,0.)).to_track_quat('-Z','Y').to_euler()
c.objects.link(camera)
scene.camera=camera
light=bpy.data.lights.new('Tangency · Neutral key','SUN')
light.energy=3.2
light.angle=.03
sun=bpy.data.objects.new(light.name,light)
sun.rotation_euler=Vector((-.31,-.67,-.58)).to_track_quat('-Z','Y').to_euler()
c.objects.link(sun)
scene.world=bpy.data.worlds.new('Tangency · Environment')
scene.world.color=(.35,.40,.45)
mat=bpy.data.materials.new('Tangency · Grey')
mat.diffuse_color=(.54,.54,.54,1)
o.data.materials.append(mat)
scene.render.filepath=str(D/'light.png')
bpy.ops.render.render(write_still=True)
report=dict(join_sha256=n.sha(D/'join.npz'),diagnostic_sha256=n.sha(D/'light.png'),
    engine=scene.render.engine,version=bpy.app.version_string,samples=int(scene.cycles.samples),
    denoising=scene.cycles.use_denoising,local_vertices=len(ids),local_triangles=len(faces),
    neck_uv_max_error=float(abs(uv[len(t):]-stored[len(t):]).max()),has_custom_normals=m.has_custom_normals,
    note='Local upper neck and cut-strip lighting experiment only. Body geometry below 0.916 omitted outside camera. No saved project loaded.')
(D/'probe.json').write_text(json.dumps(report,indent=2)+'\n')
