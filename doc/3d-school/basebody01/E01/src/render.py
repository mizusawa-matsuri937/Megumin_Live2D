"""Read the saved model, select existing variants and export raw Cycles PNG pairs."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from verify import *
def set_state(s,state):
 choose(s,'S' if state=='alt' else 'K')
 for ob in s.objects:
  if ob.get('E01_layer') in ['shoes','socks']:ob.hide_render=state not in ['main','alt']
  if ob.get('E01_design')=='K':ob.hide_render=state=='wire'
 get(s,'E01 | Cage').hide_render=state!='wire'
 get(s,'Glove.L').hide_render=state not in ['glove','cuff','ghalf','grod']
 get(s,'E01 | Grip').hide_render=state not in ['rod','grod']
 get(s,'E01 | Cuff').hide_render=state!='cuff'
 for prefix in ['Hand.L','Glove.L']:
  keys=get(s,prefix).data.shape_keys.key_blocks;keys['half'].value=float(state in ['half','ghalf']);keys['rod'].value=float(state in ['rod','grod'])
 bpy.context.view_layer.update()
def main():
 args=sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else []
 s=openmodel();gpu(s)
 d=jsonfile('records/model.json')['sha256'];data=jsonfile('records/shots.json')
 assert s.cycles.device=='GPU' or 'cpu' in args
 for m in list(s.timeline_markers):s.timeline_markers.remove(m)
 cc={o['E01']:o for o in s.objects if o.type=='CAMERA'}
 s.render.use_persistent_data=True;layer=s.view_layers[0];s.render.image_settings.color_depth='8'
 keys=[k for k in args if k in data]
 ledger=E/'records/render.jsonl';done={}
 if ledger.exists():
  for ln in ledger.read_text().splitlines():
   r=json.loads(ln)
   if r['model_sha256']==d:done[r['path']]=r
 priority=['front','l45','l90','r90','back','half_front','half_l90','court','above','below','flat_front','flat_l90','legs','ankle','arch','upper','neckL','wrist','handL','palmL','glove','cuffL','half','rod','rod_side','alt_front','alt_l90','wire_full','wire_neck','wire_foot']
 order=priority+[k for k in data if k not in priority]
 prev=''
 for mode in ['color','clay']:
  if ('color' in args or 'clay' in args) and mode not in args:continue
  layer.material_override=None if mode=='color' else bpy.data.materials['C26  |  中性白模']
  for state in ['main','flat','glove','cuff','half','ghalf','rod','grod','alt','wire']:
   if state=='wire' and mode=='clay':continue
   for k in order:
    if keys and k not in keys:continue
    a=data[k]
    if state!=a['state']:continue
    path=f'review/{mode}/{k}.png';p=E/path
    if path in done and p.exists() and sha(p)==done[path]['sha256'] and 'redo' not in args:continue
    if prev!=state:
     s.render.use_persistent_data=state!="wire"
     set_state(s,state)
     prev=state
    cam=cc[k];t=time.monotonic()
    n=(24 if mode=='color' else 16)
    if state=='wire':n=24
    if k in ('rod','wrist','neckL','neckR','nape','upper','half','rod_end','cuffL','bare_rod','glove','jaw'):n+=8
    deep=mode=='clay' and k in ('cuffL','rod','rod_side')
    s.cycles.max_bounces=6 if deep else 3
    s.cycles.diffuse_bounces=4 if deep else 1
    s.cycles.adaptive_min_samples=24 if deep else 8
    s.cycles.adaptive_threshold=.006 if deep else .014
    if deep:n=72
    shot(s,cam,a['w'],a['h'],n,p)
    assert s.camera==cam and np.max(np.abs(np.array(cam.matrix_world)-a['m']))<1.e-6
    assert p.stat().st_size>10000
    record=dict(model_sha256=d,sha256=sha(p),path=path,id=k,mode=mode,w=a['w'],h=a['h'],samples=n,engine=s.render.engine,device=s.cycles.device,camera=cam.name,state=state,diffuse_bounces=s.cycles.diffuse_bounces,seconds=round(time.monotonic()-t,2))
    with ledger.open('a')as f:f.write(json.dumps(record,ensure_ascii=False)+'\n')
    print('DONE',mode,k,record['seconds'],flush=True)
 s.render.use_persistent_data=False
if __name__=='__main__':main()
