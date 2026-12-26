"""Static stage C inspection only. No saves to the source or assembly with a head."""
import bpy,sys,math
from mathutils import Vector
from pathlib import Path
D=Path(__file__).resolve().parents[1]
args=sys.argv[sys.argv.index('--')+1:]
out=D/'review'/args[0];out.mkdir(parents=True,exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=str(D/'compatible/C01_blender.glb'),import_pack_images=True,merge_vertices=False)
s=bpy.context.scene
mesh,=[o for o in s.objects if o.type=='MESH']
assert len(mesh.data.polygons)==4984276
print('bounds',mesh.dimensions[:],flush=True)
s.render.engine='CYCLES';s.cycles.device='CPU';s.cycles.samples=12;s.cycles.max_bounces=3;s.cycles.diffuse_bounces=1
s.cycles.use_denoising=True
s.render.resolution_percentage=100;s.render.image_settings.file_format='PNG';s.render.image_settings.color_mode='RGB'
s.view_settings.view_transform='Standard'
world=bpy.data.worlds.new('Neutral studio');s.world=world;world.use_nodes=True
n=world.node_tree.nodes;links=world.node_tree.links
n['Background'].inputs['Color'].default_value=(1,1,1,1);n['Background'].inputs['Strength'].default_value=.64
panel=n.new('ShaderNodeBackground');panel.inputs['Color'].default_value=(.73,.763,.824,1)
mix=n.new('ShaderNodeMixShader');lp=n.new('ShaderNodeLightPath')
links.new(lp.outputs[0],mix.inputs[0]);links.new(n['Background'].outputs[0],mix.inputs[1]);links.new(panel.outputs[0],mix.inputs[2]);links.new(mix.outputs[0],n['World Output'].inputs[0])
def lamp(name,p,energy,size):
 data=bpy.data.lights.new(name,'AREA');data.energy=energy;data.shape='DISK';data.size=size
 ob=bpy.data.objects.new(name,data);s.collection.objects.link(ob);ob.location=p
 ob.rotation_euler=(Vector((0,0,.51))-ob.location).to_track_quat('-Z','Y').to_euler()
lamp('Soft key',(1.05,-.84,1.38),16.5,1.55)
lamp('Front fill',(.94,.80,.46),7,1.3)
lamp('Edge',(-.95,.42,1.42),12,1.13)
lamp('Back',(-1.06,-.62,.40),8,1.35)
camdata=bpy.data.cameras.new('Orthographic');camdata.type='ORTHO'
cam=bpy.data.objects.new('Inspection',camdata);s.collection.objects.link(cam);s.camera=cam
angles={'front':(0,0),'right45':(-45,0),'right90':(-90,0),'back':(180,0),'left90':(90,0),'left45':(45,0),'above':(-15,24),'below':(12,-12)}
def view(key):
 path=out/(key+'.png')
 if path.exists():return
 W,H=860,1520;scale=1.075;dest=Vector((0,0,.492))
 if key in angles:a,b=angles[key]
 elif key.startswith(('hand','palm')):
  si=-1 if 'R' in key else 1
  a=si*10 if key.startswith('hand') else si*158;b=-4
  dest=Vector((.062,si*.216,.544));W,H=880,970;scale=.131
 elif key=='chest':
  a,b=5,0;dest=Vector((.061,0,.805));W,H=1180,1100;scale=.344
 elif key=='boots':
  a,b=-12,2;dest=Vector((.03,0,.24));W,H=900,1360;scale=.516
 else:raise ValueError(key)
 if args[0]=='probe':W,H,scale=W//2,H//2,scale;s.cycles.samples=5
 a=math.radians(a);b=math.radians(b);camdata.ortho_scale=scale
 cam.location=dest+Vector((math.cos(a)*math.cos(b),math.sin(a)*math.cos(b),math.sin(b)))*2.7
 cam.rotation_euler=(dest-cam.location).to_track_quat('-Z','Y').to_euler()
 s.render.resolution_x=W;s.render.resolution_y=H;s.render.filepath=str(path)
 print('Rendering',key,flush=True)
 bpy.ops.render.render(write_still=True)
for name in args[1:]:view(name)

