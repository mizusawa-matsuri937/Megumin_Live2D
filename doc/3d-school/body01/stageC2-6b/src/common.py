from pathlib import Path
import bpy,sys,os,json,numpy as np,hashlib,math
from mathutils import Vector
sys.dont_write_bytecode=True
D=Path(__file__).resolve().parents[1];W=Path(os.environ.get('C26B_TMP',str(D/'records')))
C=D.parent/'stageC2-6'
SOURCE=C/'model/Megumin_School_C26.blend'
OUT=D/'model/Megumin_School_C26B.blend'
HOST='C25B  |  红魔校服与腿靴'
CLIP='C26B  |  胸扣背夹'
SC=['01  全身 · Live2D 材质','02  局部 · Live2D 材质','03  全身 · 白模','04  局部 · 白模']
for p in ['skin','shade','src']:sys.path.insert(0,str(D/p))
def read(p):return json.loads(p.read_text())
def write(p,o):p.write_text(json.dumps(o,indent=2,ensure_ascii=False,sort_keys=True)+'\n')
def sha(p):
 with p.open('rb')as f:return hashlib.file_digest(f,'sha256').hexdigest()
def raw(a):return hashlib.sha256(np.ascontiguousarray(a)).hexdigest()
def array(seq,key,n=1,dt='f'):
 x=np.empty(len(seq)*n,dt);seq.foreach_get(key,x)
 return x.reshape(-1,n) if n>1 else x
def att(m,name,v):
 q=m.attributes.get(name) or m.attributes.new(name,'FLOAT','POINT')
 q.data.foreach_set('value',np.ascontiguousarray(v,'f').ravel())
 return q
def group(m,k):
 # Move a Principled tree into a shared group so both sides of a UV-independent seam use the same light.
 t=m.node_tree
 g=bpy.data.node_groups.new('C26B · '+k,'ShaderNodeTree')
 g.interface.new_socket(name='Surface',in_out='OUTPUT',socket_type='NodeSocketShader')
 nodes={}
 for src in t.nodes:
  out=src.type=='OUTPUT_MATERIAL'
  n=g.nodes.new('NodeGroupOutput' if out else src.bl_idname)
  nodes[src.name]=n;n.name=src.name;n.label=src.label;n.location=src.location;n.width=src.width
  if out:continue
  for a in ('operation','distribution','subsurface_method','blend_type','samples','interpolation_type','clamp','use_clamp','only_local','inside','attribute_type','attribute_name','space','uv_map','image','interpolation','extension','data_type','normalize','noise_dimensions','noise_type','invert','vector_type','convert_from','convert_to'):
   if hasattr(src,a) and hasattr(n,a):setattr(n,a,getattr(src,a))
  for i,p in enumerate(src.inputs):
   if hasattr(p,'default_value'):n.inputs[i].default_value=p.default_value
  if src.type in ('RGB','VALUE'):n.outputs[0].default_value=src.outputs[0].default_value
  if src.type=='VALTORGB':
   a,b=src.color_ramp,n.color_ramp;b.interpolation=a.interpolation;b.color_mode=a.color_mode
   while len(b.elements)<len(a.elements):b.elements.new(.999999)
   for i,p in enumerate(a.elements):b.elements[i].position=p.position;b.elements[i].color=p.color
 for e in t.links:
  a=e.from_node;b=e.to_node
  g.links.new(nodes[a.name].outputs[list(a.outputs).index(e.from_socket)],nodes[b.name].inputs[list(b.inputs).index(e.to_socket)])
 assert all(l.is_valid for l in g.links)
 t.nodes.clear()
 q=t.nodes.new('ShaderNodeGroup');q.node_tree=g;q.location=(-190,150);q.label=m.name;q.width=258
 end=t.nodes.new('ShaderNodeOutputMaterial');end.location=(148,150);t.links.new(q.outputs[0],end.inputs[0])
 return g
def dark():
 return bpy.data.materials['C26  |  中性白模']
def mix(a,b,first,second,m1,m2):
 m=bpy.data.materials.new('C26B · '+a+' / '+b);m.use_nodes=True;m['blend_a']=a;m['blend_b']=b
 m.diffuse_color=(np.asarray(m1.diffuse_color)+np.asarray(m2.diffuse_color))*.5
 t=m.node_tree;t.nodes.clear();L=t.links.new
 def node(name,x,y):
  q=t.nodes.new('ShaderNode'+name);q.location=(x,y);return q
 attr=node('Attribute',-641,385);attr.attribute_name='Dye blend'
 curve=node('MapRange',-338,426);curve.interpolation_type='SMOOTHSTEP';curve.clamp=True
 curve.inputs['From Min'].default_value=.31;curve.inputs['From Max'].default_value=.69
 L(attr.outputs['Fac'],curve.inputs[0])
 blend=node('MixShader',156,264);L(curve.outputs[0],blend.inputs[0])
 for i,g in enumerate([first,second]):
  gn=node('Group',-178,42-150*i);gn.node_tree=g;L(gn.outputs[0],blend.inputs[i+1])
 end=node('OutputMaterial',480,258);L(blend.outputs[0],end.inputs[0])
 return m
def shoot(s,k,folder,quality=6,percent=55,mode='color',threads=8):
 data=read(C/'records/cameras.json')
 if k in ['left','right']:
  sp=read(C/'records/closer.json')[k];s.frame_set(sp['frame']);c=s.camera
  c.data.ortho_scale=sp['ortho'];c.location=Vector((.092,c.location.y,.8395))
  s.render.resolution_x=880;s.render.resolution_y=864
 else:
  a=data[k];s.frame_set(a['frame']);assert s.camera.name==a['object']
  s.render.resolution_x,s.render.resolution_y=a['px']
 bpy.context.view_layer.update()
 assert s.render.engine=='CYCLES' and s.cycles.device=='CPU'
 s.render.threads_mode='FIXED';s.render.threads=threads;s.render.use_persistent_data=True
 s.render.resolution_percentage=percent;s.cycles.samples=quality;s.cycles.use_denoising=True
 expected=dark() if mode=='clay' else None
 if s.view_layers[0].material_override!=expected:s.view_layers[0].material_override=expected
 folder.mkdir(parents=True,exist_ok=True);p=folder/(k+'.png')
 assert not p.exists(),p
 s.render.filepath=str(p);print('START',mode,k,quality,percent,flush=True)
 bpy.ops.render.render(write_still=True);print('DONE',mode,k,flush=True)
def lookup(key):
 data=read(C/'records/cameras.json');ix=0 if key in ['left','right']or data[key]['frame']<=10 else 1
 return ix
def probes(folder,keys,quality=6,percent=55):
 for k in keys:
  ix=lookup(k);s=bpy.data.scenes[SC[ix]] if SC[ix] in bpy.data.scenes else bpy.data.scenes[read(C/'records/C25C_1.json')['color/front']['rig']['scene'] if ix==0 else '02  局部 · 原材质']
  bpy.context.window.scene=s;shoot(s,k,folder,quality,percent)

