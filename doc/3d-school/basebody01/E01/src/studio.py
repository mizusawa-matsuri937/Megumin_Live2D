import sys,os
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from meshlib import *
from outfit import palette,body_parts,shader
import neck,math
SHOTS={x['id']:x for x in json.load(open(A/'records/shots.json'))}
def coll(s,n):
 c=bpy.data.collections.new(n);s.collection.children.link(c);return c
def platform():
 bpy.ops.wm.read_factory_settings(use_empty=True)
 s=bpy.context.scene;s.name='01  E01 · 标准身体'
 s.render.engine='CYCLES';s.view_settings.view_transform='Standard';s.unit_settings.system='NONE'
 c=s.cycles
 for k,v in dict(samples=24,use_adaptive_sampling=True,adaptive_min_samples=8,adaptive_threshold=.014,max_bounces=3,diffuse_bounces=1,glossy_bounces=2,transmission_bounces=2,sample_clamp_indirect=3.,use_denoising=True,denoising_input_passes='RGB_ALBEDO_NORMAL',denoising_prefilter='ACCURATE',denoiser='OPENIMAGEDENOISE').items():setattr(c,k,v)
 s.render.resolution_x=1440;s.render.resolution_y=2560;s.render.resolution_percentage=100;s.render.image_settings.file_format='PNG';s.render.image_settings.color_mode='RGB';s.render.image_settings.compression=28
 s.render.filepath='//../review/manual/'
 with bpy.data.libraries.load(str(A/'model/Megumin_School_A03.blend'),link=False) as (a,b):
  b.objects=[n for n in a.objects if n.startswith(('Hand.','Glove.','Soft key','Front fill','Edge','Back','A01 | Apron','A01 | Train')) or 'Editable head' in n]
  b.worlds=['Neutral studio']
  b.materials=['C26  |  中性白模']
 s.world=b.worlds[0]
 lights=coll(s,'80 · Studio / A03');headcol=coll(s,'01 · D02 / A03');hands=coll(s,'03 · H02-S');gloves=coll(s,'05 · G02')
 for o in b.objects:
  if o.type=='LIGHT':lights.objects.link(o)
  elif 'Editable head' in o.name:headcol.objects.link(o);head=o
  elif o.name.startswith('Hand.'):hands.objects.link(o)
  elif o.name.startswith('Glove.'):gloves.objects.link(o);o.hide_render=True
 assert len(lights.objects)==6
 bpy.context.view_layer.update()
 print('BASE',len(s.objects),s.world,head.name,flush=True)
 return s,head,hands,gloves
def skin_clone(src):
 m=src.copy();m.name='E01 | Skin · 无衣物色带'
 t=m.node_tree;principled=next(n for n in t.nodes if n.type=='BSDF_PRINCIPLED')
 def get(k):return t.nodes['Complexion · '+k]
 c=get('Edge warmth').outputs[0];t.links.new(c,principled.inputs['Emission Color']);t.links.new(c,get('Scattered light').inputs[0])
 for key,val in [('Roughness',.574),('Specular IOR Level',.108),('Coat Weight',0.),('Normal',None)]:
  i=principled.inputs[key]
  for link in list(i.links):t.links.remove(link)
  if val!=None:i.default_value=val
 for j in range(15):
  for n in list(t.nodes):
   if n.type!='OUTPUT_MATERIAL' and not any(x.is_linked for x in n.outputs):t.nodes.remove(n)
 return m
def gpu(s):
 p=bpy.context.preferences.addons['cycles'].preferences;devices=p.get_devices_for_type('METAL')
 if any(d.type=='METAL' for d in devices):
  p.compute_device_type='METAL'
  for d in devices:d.use=d.type=='METAL'
  s.cycles.device='GPU'
 else:s.cycles.device='CPU'
 print('CYCLES',s.cycles.device,flush=True)
def camera(col,key,shot):
 d=bpy.data.cameras.new(key);d.type='ORTHO';d.ortho_scale=shot['scale'];d.clip_start=.01;d.clip_end=20;d.display_size=.03
 o=bpy.data.objects.new('E01 / '+key,d);col.objects.link(o);o.matrix_world=Matrix(shot['m']);o['E01']=key
 return o
def camat(target,eye,scale,w=1840,h=1840):
 v=Vector(eye).normalized()
 m=(-v).to_track_quat('-Z','Y').to_matrix().to_4x4();m.translation=Vector(target)+v*2.7
 return dict(m=[list(k)for k in m],scale=scale,w=w,h=h)
def upper(col,P,b):
 k=np.load(E/'research/neck/socket_tangent.npz');o=create('A03 | 颈上段 · 内接',k['V'],k['F'].tolist(),col,0,False);o.data.materials.append(P[0])
 bpy.context.view_layer.update()
 if hasattr(neck,'match_normals'):print('NECK',neck.match_normals(o,b),flush=True)
 return o
def init():
 s,head,hands,gloves=platform()
 P=palette();P[0]=skin_clone(hands.objects[0].data.materials[0])
 fit={};bodies={}
 for mode in ['K','S']:
  col=coll(s,'02 · K 主体与运动服' if mode=='K' else '92 · S 备选 / 窄肩')
  bodies[mode]=body_parts(col,mode,P)
  fit[mode]=hair_check.apply_fit(head,hair_check.STUDY/('sports_'+mode+'.json'),value=float(mode=='K'),name='E01 · '+mode+' 双鬓')
  if mode=='S':col.hide_viewport=True;col.hide_render=True
 main=coll(s,'04 · 颈部接口')
 socket=upper(main,P,bodies['K'][0])
 return s,head,hands,gloves,P,bodies,fit,socket
def shot(s,o,w,h,n,p):
 s.camera=o;s.render.resolution_x=w;s.render.resolution_y=h;s.cycles.samples=n;s.render.filepath=str(p)
 p.parent.mkdir(parents=True,exist_ok=True)
 print('SHOT',p.stem,flush=True)
 bpy.ops.render.render(write_still=True,scene=s.name)
def preview():
 s,head,hands,gloves,P,bodies,fit,socket=init()
 cc=coll(s,'90 · Camera')
 gpu(s);s.render.use_persistent_data=True
 items={k:SHOTS[k] for k in ('front','l90','back','l45','half_front','neckL','handL')}
 items['wrist']=camat((.047,.195,.61),(.65,1,.18),.114)
 cams={k:camera(cc,k,v)for k,v in items.items()}
 for mode in ('K','S'):
  for k in bodies:
   fit[k].value=float(k==mode);bodies[k][0].users_collection[0].hide_render=k!=mode
  for k,x in items.items():
   if mode=='S' and k not in ('front','l90','back'):continue
   shot(s,cams[k],int(x['w']*.5),int(x['h']*.5),10,E/('work/views/'+mode+'_'+k+'.png'))
if __name__=='__main__':preview()
