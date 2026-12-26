"""Independent Blender process. Each render uses one saved view layer and original orthographic cameras."""
import sys,os
sys.dont_write_bytecode=True
sys.path.insert(0,os.path.dirname(__file__))
from body import *
def run():
 s,sha256,b=open_body()
 assert validate_layers(s)==read(P/'records/build.json')['views']
 assert sig(field(b.data.vertices,'co',3,'f'))==OLD['hashes']['xyz']
 assert check_rig(s,True)['ok']
 assert not b.modifiers[0].show_render and not b.modifiers[0].show_viewport
 assert s['E02_input']==FP
 frames.gpu(s)
 shots=read(E/'records/shots.json');cams={o['E02']:o for o in s.objects if o.type=='CAMERA'}
 assert len(cams)==73
 for mk in list(s.timeline_markers):s.timeline_markers.remove(mk)
 s.render.use_single_layer=False
 s.render.use_persistent_data=True
 s.cycles.max_bounces=4;s.cycles.diffuse_bounces=2;s.cycles.adaptive_threshold=.011;s.cycles.adaptive_min_samples=8
 ledger=P/'records/frames.jsonl'
 prior={d['path']:d for d in map(json.loads,ledger.read_text().splitlines())} if ledger.exists() else {}
 priority='front l45 l90 back r90 r45 l135 r135'.split()
 orbit=priority+[k for k in list(shots)[:26] if k not in priority]
 details='half_front neckL upper wrist wristR knees knee_side legs ankle arch'.split()
 args=sys.argv[sys.argv.index('--')+1:]
 for task in args:
  white=task.startswith('clay');shoe='shoe' in task;idx=int(shoe)
  layer=s.view_layers[idx];bpy.context.window.view_layer=layer
  for v in s.view_layers:
   v.use=v==layer
   v.material_override=bpy.data.materials['C26  |  中性白模'] if white else None
  layer.update()
  assert layer.layer_collection.children[GEAR].exclude!=shoe
  assert len([o for o in layer.objects if o.get('E01_design')=='K' and not o.hide_render])==2
  assert len([o for o in layer.objects if o.get('E01_layer') in ('shoes','socks')])==idx*16
  assert [v.name for v in s.view_layers if v.use]==[LAYERS[idx]]
  group=('clay_' if white else '')+('shoe' if shoe else 'bare')
  if task.endswith('_more'):keys=orbit[len(priority):]
  elif task.endswith('_detail'):keys=['legs','court'] if shoe else details
  elif task.endswith('_core'):keys=priority
  elif task.endswith('_first'):keys=['front']
  else:keys=orbit
  print('LAYER',layer.name,group,len(keys),flush=True)
  for k in keys:
   shot=shots[k];f='review/'+group+'/'+k+'.png'
   if f in prior:
    r=prior[f];assert r['sha256']==sha(P/f) and r['source_sha256']==sha256
    continue
   cam=cams[k];assert np.max(np.abs(np.array(cam.matrix_world)-np.array(shot['m'])))<1e-6
   assert abs(cam.data.ortho_scale-shot['scale'])<1e-6
   frames.still(s,cam,k,group,sha256,(shot['w'],shot['h']),(20 if white else 24)+(8 if k in details+['court'] else 0),layer.name)
 s.render.use_persistent_data=False
if __name__=='__main__':run()
