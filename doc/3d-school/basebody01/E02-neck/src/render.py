"""New neck comparisons, plus the full E02 orbit and both outfits from the saved revision."""
import sys,os
sys.dont_write_bytecode=True
sys.path.insert(0,os.path.dirname(__file__))
from studio import *
def draw(jobs):
 original=jobs==['before']
 root=I if original else P
 s,source,b=load(root)
 rec=read(root/'qa/reopened.json') if original else read(P/'records/build.json')
 assert sig(field(b.data.vertices,'co',3,'f'))==rec['hashes']['xyz']
 assert body.check_rig(s,True)['ok']
 cams=stage(s)
 shots=read(B/'E02/records/shots.json')
 focused=['r120','r105','r135','l120','l135','r90','l90','back']
 details={k:shot(s,cams,k)for k in focused}
 ledger=P/'records/frames.jsonl'
 prev={d['path']:d for d in map(json.loads,ledger.read_text().splitlines())} if ledger.exists() else {}
 def still(folder,k,ob,wh,n,layer):
  rel='review/'+folder+'/'+k+'.png'
  if rel in prev:
   assert prev[rel]['source_sha256']==source and sha(P/rel)==prev[rel]['sha256']
   return
  frames.still(s,ob,k,folder,source,wh,n,layer)
 for task in jobs:
  if task in ('before','after'):
   for white in (False,True):
    mode=show(s,False,white)
    folder=('clay_'if white else '')+task
    for k,ob in details.items():
     still(folder,k,ob,(996,1122),28 if not white else 22,mode)
  elif task in ('bare','shoe','clay_bare','clay_shoe'):
   white=task.startswith('clay');shoe=task.endswith('shoe');mode=show(s,shoe,white)
   keys=['front','r120','l120','l45','r45','l90','r90','back','l135','r135']
   if not white:keys+=[k for k in list(shots)[:26]if k not in keys]
   if not shoe:keys+=['neckL','neckR','nape','upper','half_front']
   for k in keys:
    spec=shots[k];ob=cams[k]
    assert np.max(abs(np.array(ob.matrix_world)-spec['m']))<1.e-6
    still(task,k,ob,(spec['w'],spec['h']),(20 if white else 24)+(8 if k not in list(shots)[:26]else 0),mode)
  else:raise ValueError(task)
 s.render.use_persistent_data=False
if __name__=='__main__':draw(sys.argv[sys.argv.index('--')+1:])
