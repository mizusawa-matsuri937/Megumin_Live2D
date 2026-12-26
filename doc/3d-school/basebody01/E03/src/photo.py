import sys,os,time
sys.dont_write_bytecode=True;sys.path.insert(0,os.path.dirname(__file__))
from common import *
from mathutils import Vector
def studio(tripo=False):
 meta=read(P/('records/tripo-model.json' if tripo else 'records/model.json'));file=P/'model'/meta['file'];assert sha(file)==meta['sha256']
 s,b,h=load(file)
 r=next(o for o in s.objects if o.type=='ARMATURE')
 prefs=bpy.context.preferences.addons['cycles'].preferences
 dev=prefs.get_devices_for_type('METAL');assert any(d.type=='METAL'for d in dev),'Need Metal'
 prefs.compute_device_type='METAL'
 for d in dev:d.use=d.type=='METAL'
 print('METAL',[d.name for d in dev if d.use],flush=True)
 s.cycles.device='GPU';s.render.engine='CYCLES';s.render.use_single_layer=False;s.render.use_persistent_data=True
 s.render.image_settings.file_format='PNG';s.render.image_settings.color_mode='RGB';s.render.image_settings.color_depth='8'
 s.render.use_compositing=False;s.render.use_sequencer=False
 s.cycles.use_denoising=True;s.cycles.max_bounces=4;s.cycles.diffuse_bounces=2
 s.cycles.adaptive_threshold=.011;s.cycles.adaptive_min_samples=8
 s.render.resolution_percentage=100
 cams={o['E02']:o for o in s.objects if o.type=='CAMERA' and o.get('E02')}
 return meta,s,r,cams
def shot(s,cams,name,center=None,scale=None):
 ref=cams[name]
 if not center and not scale:return ref
 c=bpy.data.objects.get('E03 custom shot')
 if c is None:
  c=ref.copy();c.data=ref.data.copy();c.name='E03 custom shot';s.collection.objects.link(c)
 m=ref.matrix_world.copy()
 m.translation=Vector(center or (.035,0,.578))+m.to_3x3()@Vector((0,0,2.7))
 c.matrix_world=m;c.data.ortho_scale=scale or ref.data.ortho_scale
 return c
def draw(env,row,draft=False):
 meta,s,r,cams=env;rel=row['path'];path=P/rel
 path.parent.mkdir(parents=True,exist_ok=True)
 frame=row['frame'];shoe=row.get('shoe',True)
 clay=row.get('clay',False)
 l=s.view_layers[int(shoe)]
 for layer in s.view_layers:
  layer.use=layer==l
  layer.material_override=bpy.data.materials['C26  |  中性白模'] if clay else None
 bpy.context.window.view_layer=l
 if s.frame_current!=frame:s.frame_set(frame)
 for o in [find(s,'E02 | K'),find(s,'E03 | Practice')]:
  if o.data.shape_keys:
   for k in o.data.shape_keys.key_blocks:
    if k.name.startswith('E03 · Shoulder'):k.mute=row.get('raw',False)
 l.update()
 c=shot(s,cams,row['cam'],row.get('center'),row.get('scale'));s.camera=c
 s.render.resolution_x,s.render.resolution_y=row.get('wh',[1440,2560]);s.cycles.samples=row.get('samples',20 if clay else 24)
 if draft:s.cycles.adaptive_min_samples=2
 s.render.filepath=str(path)
 start=time.monotonic()
 bpy.ops.render.render(write_still=True,scene=s.name)
 assert path.stat().st_size>5000 and s.camera==c
 entry={**row,'engine':'CYCLES','device':'METAL','samples':s.cycles.samples,'matrix':np.array(c.matrix_world).tolist(),'ortho':c.data.ortho_scale,'source_sha256':meta['sha256'],'sha256':sha(path),'seconds':round(time.monotonic()-start,3)}
 with (P/'records'/('proofs.jsonl' if draft else 'frames.jsonl')).open('a') as f:f.write(json.dumps(entry,ensure_ascii=False)+'\n')
 print('SHOT',rel,frame,entry['seconds'],flush=True)
if __name__=='__main__':
 e=studio()
 for k in [9,7,8,6,5,11,3,1,4,12,13,14,15,16,17,18,2,10,0,19]:
  angle='r45' if k in (3,4,7,8,9,11,12,13,17) else ('l90' if k in (14,15,16,18) else 'front')
  draw(e,dict(path=f'work/proof/P{k:02}.png',frame=k+1,cam=angle,wh=[432,768],samples=5,scale=1.44,center=[.035,0,.594]),True)
 e[1].render.use_persistent_data=False
