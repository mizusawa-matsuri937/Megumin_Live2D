"""Shared orthographic inspection of the unmodified C25 scene and new belt and materials."""
import bpy,sys,os,json,math,hashlib
from mathutils import Vector
from pathlib import Path
D=Path(__file__).resolve().parents[1]
W=Path(os.environ.get('C25B_TMP',str(D/'records')))
def cameras(s):
 cams={}
 def add(k,x,y,z,a,b,width,w,h):
  nm='C25B  |  '+k
  c=bpy.data.objects.get(nm)
  if not c:
   data=bpy.data.cameras.new(nm);data.type='ORTHO';data.display_size=.016;data.clip_start=.001;data.clip_end=12
   c=bpy.data.objects.new(nm,data)
   if '11   腰带与全身材质机位' not in bpy.data.collections:s.collection.children.link(bpy.data.collections.new('11   腰带与全身材质机位'))
   bpy.data.collections['11   腰带与全身材质机位'].objects.link(c)
   c.hide_set(True)
  r,t=map(math.radians,[a,b])
  target=Vector((x,y,z));c.location=target+Vector((math.cos(t)*math.cos(r),math.cos(t)*math.sin(r),math.sin(t)))*2.7
  c.rotation_euler=(target-c.location).to_track_quat('-Z','Y').to_euler()
  c.data.ortho_scale=width;c['pixels']=[w,h]
  cams[k]=dict(pos=list(c.location),target=list(target),angles=[a,b],ortho=width,px=[w,h])
 for k,a,b in [('overall',0,0),('m45',-45,0),('p45',45,0),('m90',-90,0),('p90',90,0),('back',180,0),('rear45',132,5)]:
  add(k,0,0,.492,a,b,1.065,890,1660)
 add('belt',.080,0,.682,0,0,.110,1592,832)
 add('buckle',.084,-.006,.683,-27,18,.091,1450,970)
 add('side',.076,.010,.682,52,-9,.129,1380,990)
 add('waist',.052,0,.655,0,0,.288,1280,1140)
 add('coat',.015,0,.487,-22,6,.646,1300,1380)
 add('legs',.02,0,.272,0,0,.582,918,1590)
 add('skin',.042,0,.486,0,0,.281,1380,1080)
 add('knees',.03,0,.380,-10,1,.284,1350,1230)
 add('boots',.036,0,.178,0,0,.400,1110,1490)
 add('laces',.042,0,.292,14,-4,.274,1450,896)
 add('sole',.048,0,.075,-38,7,.31,1410,932)
 add('trim',.046,0,.567,32,-5,.347,1310,960)
 add('upper',.036,0,.820,0,0,.362,1150,970)
 return cams
def view(s,k):
 c=bpy.data.objects['C25B  |  '+k];s.camera=c;s.render.resolution_x,s.render.resolution_y=list(c['pixels']);return c
def shoot(s,folder,keys,samples=14,small=False):
 s.render.threads_mode='FIXED';s.render.threads=7;s.render.use_persistent_data=True
 s.render.engine='CYCLES';s.cycles.device='CPU';s.cycles.samples=samples;s.cycles.use_denoising=True
 s.render.resolution_percentage=55 if small else 100
 folder.mkdir(parents=True,exist_ok=True)
 clay=bpy.data.materials.new('Inspection · plain');clay.use_nodes=True
 bs=clay.node_tree.nodes.get('Principled BSDF');bs.inputs['Base Color'].default_value=(.43,.46,.53,1);bs.inputs['Roughness'].default_value=.76
 for name in keys:
  k,_,mode=name.partition('_')
  view(s,k);s.view_layers[0].material_override=clay if mode=='clay' else None
  path=folder/(name+'.png')
  if path.exists():continue
  print('render',name,flush=True)
  s.render.filepath=str(path)
  bpy.ops.render.render(write_still=True)
if __name__=='__main__':
 args=sys.argv[sys.argv.index('--')+1:]
 s=bpy.context.scene;cam=cameras(s)
 assert args[0] in ('before','after')
 if args[0]=='before':
  assert len([x for x in s.objects if x.type=='MESH'])==17
  (D/'records/cameras.json').write_text(json.dumps(cam,indent=2))
 else:assert cam==json.loads((D/'records/cameras.json').read_text())
 shoot(s,Path(os.environ.get('C25B_RENDER_PATH',str(D/'review'/args[0]))),args[1:] or list(cam)+[k+'_clay' for k in ('belt','buckle','side')])
