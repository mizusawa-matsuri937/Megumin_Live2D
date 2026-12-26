"""Open only the saved project, then validate and render the recorded orthographic views."""
import sys,json,time,hashlib
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from common import *
from snapshot import snapshot
def sha(p):
 with p.open('rb') as f:
  h=hashlib.sha256()
  for chunk in iter(lambda:f.read(4*1024*1024),b''):h.update(chunk)
  return h.hexdigest()
def main():
 args=sys.argv[sys.argv.index('--')+1:]
 d=sha(MODEL)
 assert d==file("model.json")["sha256"]
 bpy.ops.wm.open_mainfile(filepath=str(MODEL),load_ui=False,use_scripts=False)
 assert not list(bpy.data.libraries)
 shots=file('shots.json');scenes=[bpy.data.scenes[k] for k in file('assembly.json')['scenes']]
 assert scenes[0].view_layers[0].material_override is None and scenes[1].view_layers[0].material_override
 if 'audit' in args:
  s=scenes[0];bpy.context.window.scene=s;s.frame_set(1)
  data=snapshot(s,A/'qa/reopened.json')
  print('SUMMARY',data['summary'],flush=True)
  for s in scenes:
   assert len([o for o in s.objects if o.type=='MESH'])==24
   for shot in shots:
    s.frame_set(shot['frame']);o=s.camera
    assert o.get('A03_id')==shot['id'],(s.name,shot['frame'],o.name)
    assert np.allclose(o.matrix_world,shot['m'],atol=1e-6) and abs(o.data.ortho_scale-shot['scale'])<1e-6
   s.frame_set(1)
  dump('reopened.json',dict(sha256=d,cameras=len(shots),scenes=[s.name for s in scenes],ok=True,summary=data['summary']))
  import prove
  prove.main()
  if len(args)==1:return
 assert file('reopened.json')['sha256']==d
 ledger=R/'render.jsonl'; previous={}
 if ledger.exists():
  for line in ledger.read_text().splitlines():
   x=json.loads(line)
   if x['model_sha256']==d:previous[x['path']]=x['sha256']
 assert json.loads((A/'qa/proof.json').read_text())['pass_all']
 priorities=['l120','rearL','locksL','half_l90','napeL','neckline','l90','l105','l135','l150','boots','legs','r120','r105','r135','r150','rearL','jawL','neckL','jawR','neckR','half_l90','half_r90','rearL','rearR','napeL','napeR','under','front','half_front','match_face','jaw','half_r45','half_r90','r90','back','half_back','low','nape','locks','claspR','handR','legs','match_front','match_m45','match_p45']
 shots.sort(key=lambda i:priorities.index(i['id']) if i['id'] in priorities else 200)
 keys=[k[5:] for k in args if k.startswith('only=')]
 for mode,s in zip(['color','clay'],scenes):
  if ('color' in args or 'clay' in args) and mode not in args:continue
  bpy.context.window.scene=s
  if 'cpu' not in args:gpu(s)
  s.render.use_persistent_data=True
  if mode=='color' and 'all' in args:
   from lab import plate,zoom
   if not (R/'closeups.json').is_file():
    a=plate(s,A/'art/collar120.png')
    b=zoom(s,'boots',175,189,.042,680,1040,24,A/'art/motif.png')
    dump('closeups.json',dict(sha256=d,collar120=a,motif=b))
   s.frame_set(1)
  for x in shots:
   if keys and x['id'] not in keys:continue
   path='review/'+mode+'/'+x['id']+'.png';p=A/path
   if path in previous and p.exists() and sha(p)==previous[path]:
    continue
   s.frame_set(x['frame']);c=s.camera
   assert c.get('A03_id')==x['id']
   n=x['samples' if mode=='color' else 'white_samples'];t=time.monotonic()
   shoot(s,c,x['w'],x['h'],n,p)
   assert p.exists() and p.stat().st_size>8192
   row=dict(id=x['id'],mode=mode,frame=x['frame'],w=x['w'],h=x['h'],samples=n,path=path,camera=c.name,scene=s.name,device=s.cycles.device,model_sha256=d,sha256=sha(p),seconds=round(time.monotonic()-t,3))
   with ledger.open('a') as f:f.write(json.dumps(row,ensure_ascii=False)+'\n')
  s.render.use_persistent_data=False
 print('RENDER END',flush=True)
 if 'all' in args:
  from inspect_neck import diagnostic
  diagnostic()
  from lab import unlit
  bpy.ops.wm.open_mainfile(filepath=str(MODEL),load_ui=False,use_scripts=False)
  s=bpy.data.scenes[file('assembly.json')['scenes'][0]]
  bpy.context.window.scene=s;gpu(s);s.render.use_persistent_data=True
  unlit(s,A/'research/finalcolor')
  print('ALL DIAGNOSTICS COMPLETE',flush=True)
if __name__=='__main__':main()
