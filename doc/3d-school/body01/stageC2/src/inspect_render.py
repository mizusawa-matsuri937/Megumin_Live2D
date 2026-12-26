"""Static stage C inspection only. No saves to the source or assembly with a head."""
import bpy,sys,math
from mathutils import Vector
from pathlib import Path
import json,hashlib,time
D=Path(__file__).resolve().parents[1]
C=D.parent/'stageC'
args=sys.argv[sys.argv.index('--')+1:]
out=D/'render';out.mkdir(parents=True,exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=str(C/'compatible/C01_blender.glb'),import_pack_images=True,merge_vertices=False)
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
s.render.use_persistent_data=True
s.cycles.samples=14
s.render.threads_mode='FIXED';s.render.threads=8
source=mesh.data.materials[0]
def mkmat(wires):
 m=bpy.data.materials.new('Surface triangles' if wires else 'Solid clay');m.use_nodes=True
 mat=m.node_tree;bs=mat.nodes.get('Principled BSDF')
 bs.inputs['Base Color'].default_value=(.53,.55,.59,1);bs.inputs['Roughness'].default_value=.73
 if wires:
  w=mat.nodes.new('ShaderNodeWireframe');w.use_pixel_size=True;w.inputs[0].default_value=.86
  color=mat.nodes.new('ShaderNodeMixRGB');color.inputs[1].default_value=(.65,.78,.84,1)
  color.inputs[2].default_value=(.027,.07,.094,1)
  mat.links.new(w.outputs[0],color.inputs[0]);mat.links.new(color.outputs[0],bs.inputs['Base Color'])
 return m
clay=mkmat(False);wire=mkmat(True)
views={}
def setup(name,w,h,scale,xyz,a,b,modes):
 views[name]=dict(resolution=[w,h],ortho_scale=scale,target=list(xyz),azimuth=a,elevation=b,modes=modes.split())
for k in ['handR','handL','palmR','palmL']:
 si=-1 if 'R' in k else 1
 setup(k,880,970,.131,(.062,si*.216,.544),si*10 if k.startswith('hand') else si*158,-4,'clay')
setup('nailR',880,870,.053,(.062,-.230,.517),-48,-18,'pbr clay wire')
setup('nailL',880,870,.053,(.062,.230,.517),148,-12,'pbr clay wire')
setup('cuffR',940,870,.174,(.054,-.201,.595),-45,-46,'pbr clay')
setup('cuffL',940,870,.174,(.054,.201,.595),45,-46,'clay')
setup('chest',1180,1100,.344,(.061,0,.805),5,0,'clay')
setup('boots',900,1360,.516,(.03,0,.24),-12,2,'clay')
setup('hem',1040,770,.147,(.081,0,.58),-45,0,'pbr clay')
setup('buckle',850,650,.137,(.082,0,.686),-26,4,'pbr clay')
setup('ankles',960,660,.22,(.045,0,.049),-27,2,'clay')
setup('neck',980,670,.198,(.022,0,.929),-39,23,'pbr clay')
setup('bow',780,770,.113,(.049,-.053,.251),-27,22,'pbr clay')
setup('soles',900,710,.215,(.043,0,.03),0,-86,'clay')
setup('front',860,1520,1.075,(0,0,.492),0,0,'clay')
info={'UTC':time.strftime('%FT%TZ',time.gmtime()),'Blender':bpy.app.version_string,
'source':str((C/'compatible/C01_blender.glb').relative_to(D.parent)),
'triangles':len(mesh.data.polygons),'vertices':len(mesh.data.vertices),
'dimensions':list(mesh.dimensions),'uv':list(mesh.data.uv_layers.keys()),'material':source.name,
'packed_images':[[x.name,list(x.size),x.colorspace_settings.name] for x in bpy.data.images if x.packed_file],
'views':views,'engine':s.render.engine,'color':s.view_settings.view_transform}
if not (D/'records/blender.json').exists():
 (D/'records/blender.json').write_text(json.dumps(info,indent=2))
def photo(k,v,mode):
 dest=Vector(v['target']);a,b=map(math.radians,[v['azimuth'],v['elevation']])
 path=out/(k+'_'+mode+'.png')
 if path.exists():return
 mesh.data.materials[0]={'pbr':source,'clay':clay,'wire':wire,'d02light':source}[mode]
 s.cycles.use_denoising=mode!='wire';s.cycles.samples=16 if mode=='wire' else 14
 camdata.ortho_scale=v['ortho_scale']
 cam.location=dest+Vector((math.cos(a)*math.cos(b),math.sin(a)*math.cos(b),math.sin(b)))*2.7
 cam.rotation_euler=(dest-cam.location).to_track_quat('-Z','Y').to_euler()
 s.render.resolution_x,s.render.resolution_y=v['resolution']
 s.render.filepath=str(path)
 print('C2·',path.name,flush=True)
 bpy.ops.render.render(write_still=True)
for mode in ['clay','wire','pbr']:
 for k,v in views.items():
  if mode in v['modes'] and (not args or k in args):photo(k,v,mode)

