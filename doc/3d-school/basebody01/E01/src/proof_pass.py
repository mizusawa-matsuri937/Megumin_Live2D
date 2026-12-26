"""Separate process for a clean Cycles retake and a flat object-colour diagnostic.
Neither operation changes the saved Blender project or retouches an image."""
from pathlib import Path
import sys,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from verify import *
from render import set_state
def rendercheck():
 s=openmodel();gpu(s)
 assert s.cycles.device=='GPU'
 d=sha(MODEL);shots=jsonfile('records/shots.json')
 for mk in list(s.timeline_markers):s.timeline_markers.remove(mk)
 cameras={c.get('E01'):c for c in s.objects if c.type=='CAMERA'}
 s.render.use_persistent_data=False
 args=sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else []
 if not args or 'wire' in args:
  set_state(s,'wire')
  if 'neutral' in args:
   for name in ['Hand.R','Hand.L','A03 | 颈']:
    get(s,name).data.materials[0]=bpy.data.materials['C26  |  中性白模']
  for k in ['wire_full','wire_neck']:
   t=time.monotonic();x=shots[k];path=f'review/color/{k}.png';p=E/path;cam=cameras[k]
   assert s.view_layers[0].material_override is None
   shot(s,cam,x['w'],x['h'],24,p)
   r=dict(model_sha256=d,sha256=sha(p),path=path,id=k,mode='color',w=x['w'],h=x['h'],samples=24,engine=s.render.engine,device=s.cycles.device,camera=cam.name,state='wire',seconds=round(time.monotonic()-t,2),retake='fresh process, no persistent data',socket_material='clay'if 'neutral'in args else 'normal')
   with (E/'records/render.jsonl').open('a')as f:f.write(json.dumps(r,ensure_ascii=False)+'\n')
   print('RETAKE',k,r['seconds'],flush=True)
 if args and 'ids' not in args:return
 set_state(s,'main')
 colors={'head':(112,76,99),'hand':(254,208,108),'body':(56,166,171),'neck':(240,157,108),'shirt':(235,236,242),'shorts':(91,96,151),'shoes':(197,77,92),'socks':(111,133,188)}
 material=bpy.data.materials.new('Proof · objects');material.use_nodes=True;t=material.node_tree
 n=t.nodes.new('ShaderNodeObjectInfo');em=t.nodes.new('ShaderNodeEmission');t.links.new(n.outputs['Color'],em.inputs['Color']);t.links.new(em.outputs[0],next(x for x in t.nodes if x.type=='OUTPUT_MATERIAL').inputs['Surface'])
 s.view_layers[0].material_override=material;s.render.film_transparent=True;s.render.image_settings.color_mode='RGBA'
 s.cycles.use_adaptive_sampling=False;s.cycles.use_denoising=False;s.render.dither_intensity=0.;s.render.filter_size=.01
 maps={}
 for o in s.objects:
  if o.type!='MESH' or o.hide_render or all(c.hide_render for c in o.users_collection):continue
  key=o.get('E01_part')or o.get('E01_layer')or ('hand'if o.name.startswith('Hand.')else 'head'if 'Editable head'in o.name else 'neck' if o.name.startswith('A03 | 颈') else None)
  c=np.array(colors[key])/255.;c=np.where(c<=.04045,c/12.92,((c+.055)/1.055)**2.4)
  o.color=(*c,1.);maps[o.name]=key
 assert len(maps)==23 and set(maps.values())==set(colors)
 for k in ['front','l90','back']:
  shot(s,cameras[k],720,1280,1,E/('qa/objects_'+k+'.png'))
 dump('qa/objects.json',dict(model_sha256=d,pass_type='Cycles Object Info Color, one sample, no denoising, orthographic at half-resolution',colors_sRGB=colors,visible=maps))
if __name__=='__main__':rendercheck()
