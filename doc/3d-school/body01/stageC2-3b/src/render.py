"""C2-3b. Repeat H02 lighting and framing, including its exact reference centre."""
import bpy,sys,math,json,hashlib
from mathutils import Vector
from pathlib import Path
D=Path(__file__).resolve().parents[1]
args=sys.argv[sys.argv.index('--')+1:]
out=D/'review'/'renders';out.mkdir(parents=True,exist_ok=True)
views=json.loads((D/'records/cameras.json').read_text())
v=args.pop(0)
assert v in ('H02','H02-S')
a=json.loads((D/'records/shape.json').read_text())
fp=D/'model/H02-S.glb' if v=='H02-S' else D.parent/'stageC2-3/compatible/H02_blender.glb'
assert hashlib.sha256(fp.read_bytes()).hexdigest()==a['output_sha256' if v=='H02-S' else 'input_sha256']
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=str(fp),import_pack_images=True,merge_vertices=False)
s=bpy.context.scene
mesh,=[o for o in s.objects if o.type=='MESH']
assert len(mesh.data.polygons)==a['triangles']
bpy.context.view_layer.update()
bb=[mesh.matrix_world@Vector(p) for p in mesh.bound_box]
center=sum(bb,Vector((0,0,0)))/8
H=mesh.dimensions.z
info={'app':bpy.app.version_string,'vertices':len(mesh.data.vertices),'polygons':len(mesh.data.polygons),'triangles':len(mesh.data.loop_triangles),'center_BU':list(center),'size_BU':list(mesh.dimensions),'uv':list(mesh.data.uv_layers.keys()),'materials':[m.name for m in mesh.data.materials],'maps':[[im.name,list(im.size),im.colorspace_settings.name] for im in bpy.data.images if im.packed_file]}
ref=json.loads((D.parent/'stageC2-3/records/blender.json').read_text())
assert H==ref['size_BU'][2]
center=Vector(ref['center_BU'])
info['render_center']=list(center)
(D/('records/'+v+'_blender.json')).write_text(json.dumps(info,ensure_ascii=False,indent=2))
print('Inspection:',info,flush=True)
original=mesh.data.materials[0]
clay=bpy.data.materials.new('Matte clay');clay.use_nodes=True
bs=clay.node_tree.nodes.get('Principled BSDF')
bs.inputs['Base Color'].default_value=(.47,.5,.56,1)
bs.inputs['Roughness'].default_value=.78
s.render.use_persistent_data=True
s.render.threads_mode='FIXED';s.render.threads=8
print('bounds',mesh.dimensions[:],flush=True)
s.render.engine='CYCLES';s.cycles.device='CPU';s.cycles.samples=16;s.cycles.max_bounces=3;s.cycles.diffuse_bounces=1
s.cycles.use_denoising=True
s.render.resolution_percentage=100;s.render.image_settings.file_format='PNG';s.render.image_settings.color_mode='RGB'
s.view_settings.view_transform='Standard'
world=bpy.data.worlds.new('Neutral studio');s.world=world;world.use_nodes=True
n=world.node_tree.nodes;links=world.node_tree.links
n['Background'].inputs['Color'].default_value=(1,1,1,1);n['Background'].inputs['Strength'].default_value=.52
panel=n.new('ShaderNodeBackground');panel.inputs['Color'].default_value=(.73,.763,.824,1)
mix=n.new('ShaderNodeMixShader');lp=n.new('ShaderNodeLightPath')
links.new(lp.outputs[0],mix.inputs[0]);links.new(n['Background'].outputs[0],mix.inputs[1]);links.new(panel.outputs[0],mix.inputs[2]);links.new(mix.outputs[0],n['World Output'].inputs[0])
def lamp(name,p,energy,size):
 data=bpy.data.lights.new(name,'AREA');data.energy=energy*H*H;data.shape='DISK';data.size=size*H
 ob=bpy.data.objects.new(name,data);s.collection.objects.link(ob);ob.location=center+Vector((p[0],p[1],p[2]-.5))*H
 ob.rotation_euler=(center-ob.location).to_track_quat('-Z','Y').to_euler()
lamp('Soft key',(1.05,-.84,1.38),16.5,1.55)
lamp('Front fill',(.94,.80,.46),7,1.3)
lamp('Edge',(-.95,.42,1.42),12,1.13)
lamp('Back',(-1.06,-.62,.40),8,1.35)
camdata=bpy.data.cameras.new('Orthographic');camdata.type='ORTHO'
cam=bpy.data.objects.new('Inspection',camdata);s.collection.objects.link(cam);s.camera=cam
camdata.clip_start=.001;camdata.clip_end=20
def render(key,mode):
 label,a,b,zoom,px,py,pz=views[key]
 f=out/(v+'_'+key+'_'+mode+'.png')
 if f.exists():return
 aa,bb=map(math.radians,(a,b));direction=Vector((math.cos(aa)*math.cos(bb),math.sin(aa)*math.cos(bb),math.sin(bb)))
 target=center+Vector((px,py,pz))*H
 cam.location=target+direction*H*2.6
 cam.rotation_euler=(-direction).to_track_quat('-Z','Y').to_euler()
 camdata.ortho_scale=H*1.095/zoom
 w,h=(820,1360) if zoom==1 else (1000,1000)
 if key in ('hand','reverse'):w,h=980,1290
 if key in ('nails','webs','pads','tips'):
  w,h=1200,860
  camdata.ortho_scale*=w/h
 s.render.resolution_x=w;s.render.resolution_y=h
 mesh.data.materials[0]=original if mode=='pbr' else clay
 s.render.filepath=str(f)
 print('Rendering',f.name,flush=True)
 bpy.ops.render.render(write_still=True)
for mode in (['pbr','clay'] if not args or args[0]!='clay' else ['clay']):
 if args and args[0]=='clay':args.pop(0)
 for k in (args if args else list(views)):
  render(k,mode)

