import random,json,sys,ast
from pathlib import Path
from string import ascii_uppercase as ABC
root=Path('../../colab_outputs/eval_audition_all_epochs')
jobs=Path('jobs.json')
if sys.argv[1]=='init':
 assert not jobs.exists()
 sys.path.insert(0,'../payload')
 from recipe import PROMPTS
 script=ast.parse(Path('../payload/audition.py').read_text())
 data={s.targets[0].id:ast.literal_eval(s.value) for s in script.body if isinstance(s,ast.Assign) and s.targets[0].id in ('SAME','LINES')}
 cfg=json.loads((root/'settings.json').read_text())
 rng=random.Random(cfg['seed'])
 rng.shuffle([0]*cfg['epochs']) # advance random state without generating any epoch identifiers
 keys=[*PROMPTS,'empty']
 rng.shuffle(keys)
 blind=random.Random(51277)
 tasks={}
 for no,(k,t) in enumerate([(k,data['SAME']) for k in keys]+list(data['LINES'].items()),1):
  tasks[str(no)]=dict(style=k,instruct=PROMPTS.get(k,''),text=t,order=blind.sample(range(1,7),6))
 jobs.write_text(json.dumps(tasks,ensure_ascii=False,indent=2))
 print([(n,v['style'])for n,v in tasks.items()])
else:
 n=int(sys.argv[1]);job=json.loads(jobs.read_text())[str(n)]
 file=Path(f'votes/t{n:02}.json')
 if file.exists():print('DONE');sys.exit()
 rows=sys.stdin.read().strip()
 if not rows:
  print(json.dumps([job['text'],job['style'],job['instruct'],job['order']],ensure_ascii=False))
 else:
  lines=rows.splitlines()
  assert len(lines)==7
  rank=lines.pop().strip()
  assert sorted(rank)==list('ABCDEF')
  votes=[]
  for i,line in enumerate(lines):
   a,x,y,z,r,note=line.split(maxsplit=5)
   assert a==ABC[i] and len(note)>=8 and r in '012'
   scores=[float(val) for val in (x,y,z)]
   assert all(v>=1 and v<=5 and v*2==int(v*2) for v in scores)
   votes.append(dict(test=n,voice=job['order'][i],tone=scores[0],emotion=scores[1],clarity=scores[2],risk=int(r),reason=note,rank=rank.index(a)+1))
  with file.open('x')as f:json.dump(votes,f,ensure_ascii=False,indent=2)
  print('OK',n,rank)
