"""C01 diagnostic projections only, never used as a rebuilt hand or as Tripo inputs."""
from pathlib import Path
import sys, json, math, bpy
import numpy as np
from mathutils import Vector
sys.dont_write_bytecode=True
D=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(D.parent/'stageC2/hands'))
import audit as a
from finger_check import mapped_arrays
out=D/'qa'/'C01';out.mkdir(exist_ok=True)
v,f,t,_=mapped_arrays()
A=json.loads((D.parent/'stageC2/hands/metrics.json').read_text())['right']
Q=(v[:,[0,2,1]].astype(float)+t[[0,2,1]])*[1,-1,1]
o=np.asarray(A['origin_BU'])
basis=np.array([A['axes']['dorsal'],-np.asarray(A['axes']['toward_little']),A['axes']['toward_wrist']]).T
assert np.linalg.det(basis)>.999
mask=(Q[:,1]<-.137)&(Q[:,2]>.47)&(Q[:,2]<.675)
ind=f[mask[f].all(1)]
local=(Q-o)@basis
ind=ind[(local[ind,2]<.113).all(1)]
p,inv=np.unique(local[ind.ravel()],axis=0,return_inverse=True)
tri=inv.reshape(-1,3);tri=tri[(tri[:,0]!=tri[:,1])&(tri[:,1]!=tri[:,2])&(tri[:,2]!=tri[:,0])]
edges=a.unique_edges(tri)
adj=[[] for _ in p]
for i,j in edges.tolist():adj[i].append(j);adj[j].append(i)
seen=np.zeros(len(p),bool)
q=[np.linalg.norm(p,axis=1).argmin()];seen[q[0]]=True
while q:
 for i in adj[q.pop()]:
  if not seen[i]:seen[i]=True;q.append(i)
ids,rev=np.unique(tri[seen[tri].all(1)].ravel(),return_inverse=True)
x=p[ids];ft=rev.reshape(-1,3)
assert 78000<len(ft)<145000
bpy.ops.wm.read_factory_settings(use_empty=True)
s=bpy.context.scene
mesh=bpy.data.meshes.new('C01 actual hand, transient crop')
mesh.from_pydata(x.tolist(),[],ft.tolist())
mesh.update()
mesh.polygons.foreach_set('use_smooth',np.ones(len(ft),dtype=bool))
hand=bpy.data.objects.new('C01 native reference',mesh);s.collection.objects.link(hand)
m=bpy.data.materials.new('neutral');m.use_nodes=True;bs=m.node_tree.nodes.get('Principled BSDF')
bs.inputs['Roughness'].default_value=.72;bs.inputs['Base Color'].default_value=(.35,.385,.415,1)
mesh.materials.append(m)
s.render.engine='CYCLES';s.cycles.device='CPU';s.cycles.samples=8;s.cycles.use_denoising=True
s.cycles.max_bounces=3;s.render.use_persistent_data=True
s.render.resolution_x=560;s.render.resolution_y=960;s.render.resolution_percentage=100;s.render.image_settings.file_format='PNG';s.render.image_settings.color_mode='RGB'
s.render.threads_mode='FIXED';s.render.threads=6;s.view_settings.view_transform='Standard'
world=bpy.data.worlds.new('Diffuse');s.world=world;world.use_nodes=True
world.node_tree.nodes['Background'].inputs['Strength'].default_value=.7;world.node_tree.nodes['Background'].inputs['Color'].default_value=(1,1,1,1)
camdata=bpy.data.cameras.new('Ortho');camdata.type='ORTHO';camdata.ortho_scale=.126;camdata.clip_start=.001
cam=bpy.data.objects.new('Ortho',camdata);s.collection.objects.link(cam);s.camera=cam
target=Vector((.000,.004,.056))
def add(k,p,w):
 b=bpy.data.lights.new(k,'AREA');b.energy=w;b.size=.2
 obj=bpy.data.objects.new(k,b);s.collection.objects.link(obj);obj.location=p
 obj.rotation_euler=(target-obj.location).to_track_quat('-Z','Y').to_euler()
add('key',(.17,-.16,.24),.65);add('fill',(-.14,.14,.16),.45)
angles={'front':0,'left45':45,'left':90,'back':180,'right':-90,'right45':-45}
for name,az in angles.items():
 path=out/(name+'.png')
 if path.exists():continue
 ang=math.radians(az)
 cam.location=target+Vector((math.cos(ang),math.sin(ang),0))*.48
 cam.rotation_euler=(target-cam.location).to_track_quat('-Z','Y').to_euler()
 s.render.filepath=str(path);bpy.ops.render.render(write_still=True)
(out/'method.json').write_text(json.dumps({'source':'C01_blender.glb','clip':'exact-position connected component of middle tip, triangle vertices below s = 0.113 BU. Open wrist, no filling.','face_count':len(ft),'new_vertices':0,'basis':basis.tolist(),'angles':angles,'units':'BU','description':'original glove and long nails retained; clay material, C2-2 pose and orientation diagnosis only'},indent=2))

