import sys,os
sys.dont_write_bytecode=True;sys.path.insert(0,os.path.dirname(__file__))
from photo import *
def sample(i,k='front',draft=False,clay=False,shoe=True):
 fix=i in (0,19)
 o=dict(path=f"{'work/tripo-layers' if draft else 'review'}/T{i:02}/{'clay_' if clay else ''}{'shoe' if shoe else 'bare'}_{k}.png",frame=i+1,cam=k,clay=clay,shoe=shoe,wh=[1440,2560] if fix else [1800,2560],samples=24)
 if not fix:
  if i>=16:o.update(center=[.202,0,.535],scale=1.27,wh=[2048,2560])
  elif 12<=i<=15:o.update(center=[.138,-.05,.585],scale=1.32,wh=[2048,2560])
  elif i in range(3,8):o.update(center=[.026,0,.661],scale=1.44)
  else:o.update(center=[.055,0,.583],scale=1.26)
 if draft:o.update(wh=[n//4 for n in o['wh']],samples=5)
 return o
if __name__=='__main__':
 env=studio(True);s=env[1]
 if sys.argv[-1]=='--preview':
  for i,k in [(6,'front'),(1,'front'),(9,'r45'),(14,'r45'),(18,'r45'),(5,'l90')]:draw(env,sample(i,k,True),True)
 else:
  rows=read(P/'records/plan.json')
  known={q['path']:q for q in map(json.loads,(P/'records/frames.jsonl').read_text().splitlines())}if (P/'records/frames.jsonl').exists()else {}
  for row in rows:
   p=row['path']
   if p in known and known[p]['source_sha256']==env[0]['sha256'] and (P/p).exists() and sha(P/p)==known[p]['sha256']:continue
   draw(env,row)
 s.render.use_persistent_data=False
