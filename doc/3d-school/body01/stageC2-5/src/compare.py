"""Shared orthographic inspection of the unmodified C2-4 scene and new upper uniform."""
import bpy,sys,os,json,math,hashlib
from mathutils import Vector
from pathlib import Path
D=Path(__file__).resolve().parents[1]
W=Path(os.environ.get('C25_TMP',str(D/'records')))
def cameras(s):
 cams={}
 def add(k,x,y,z,a,b,width,w,h):
  nm='C25  |  '+k
  c=bpy.data.objects.get(nm)
  if not c:
   data=bpy.data.cameras.new(nm);data.type='ORTHO';data.display_size=.016;data.clip_start=.001;data.clip_end=12
   c=bpy.data.objects.new(nm,data)
   if '06   上半身机位' not in bpy.data.collections:s.collection.children.link(bpy.data.collections.new('06   上半身机位'))
   bpy.data.collections['06   上半身机位'].objects.link(c)
   c.hide_set(True)
  r,t=map(math.radians,[a,b])
  target=Vector((x,y,z));c.location=target+Vector((math.cos(t)*math.cos(r),math.cos(t)*math.sin(r),math.sin(t)))*2.7
  c.rotation_euler=(target-c.location).to_track_quat('-Z','Y').to_euler()
  c.data.ortho_scale=width;c['pixels']=[w,h]
  cams[k]=dict(pos=list(c.location),target=list(target),angles=[a,b],ortho=width,px=[w,h])
 for k,a,b in [('front',0,0),('m45',-45,0),('p45',45,0),('m90',-90,0),('p90',90,0),('back',180,0),('top',-25,32),('under',32,-21),('rear45',134,6)]:
  add(k,.036,0,.823,a,b,.358,1320,1160)
 add('collar',.05,0,.918,-19,14,.163,1360,980)
 add('tie',.082,0,.802,0,0,.272,880,1520)
 add('knot',.077,0,.911,16,-3,.112,1220,980)
 add('clasp',.09,0,.825,-14,10,.161,1340,1000)
 add('braid',.058,-.103,.826,-43,-8,.151,1410,970)
 add('fold',.044,.110,.831,56,16,.156,1330,940)
 add('tip',.070,0,.744,12,-6,.151,1190,1000)
 add('overall',0,0,.492,0,0,1.075,860,1520)
 return cams
def view(s,k):
 c=bpy.data.objects['C25  |  '+k];s.camera=c;s.render.resolution_x,s.render.resolution_y=list(c['pixels']);return c
def shoot(s,folder,keys,samples=16,small=False):
 s.render.threads_mode='FIXED';s.render.threads=8;s.render.use_persistent_data=True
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
  assert len([x for x in s.objects if x.type=='MESH'])==5
  (D/'records/cameras.json').write_text(json.dumps(cam,indent=2))
 else:assert cam==json.loads((D/'records/cameras.json').read_text())
 shoot(s,Path(os.environ.get('C25_RENDER_PATH',str(D/'review'/args[0]))),args[1:] or list(cam)+[k+'_clay' for k in ('front','clasp','knot','braid','top','tip')])
