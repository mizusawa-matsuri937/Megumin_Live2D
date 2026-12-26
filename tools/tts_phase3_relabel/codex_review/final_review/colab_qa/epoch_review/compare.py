import json,statistics,collections
from pathlib import Path
from statistics import mean
jobs=json.loads(Path("jobs.json").read_text())
voices=range(1,7)
alltests=list(range(1,19))
by={}
for t in alltests:
 p=Path(f'votes/t{t:02}.json')
 if not p.exists():continue
 r=json.loads(p.read_text())
 assert len(r)==6 and sorted(x['rank'] for x in r)==list(voices)
 assert [x['voice'] for x in r]==jobs[str(t)]['order']
 for x in r:
  assert x['test']==t
  by[t,x['voice']]=x
def grade(x):
 return .35*x['tone']+.35*x['emotion']+.30*x['clarity']
def summary(v,ts=alltests):
 items=[by[t,v] for t in ts]
 return [mean(x['rank'] for x in items),sum(x['rank']==1 for x in items),sum(x['rank']<=2 for x in items),sum(x['rank']>=5 for x in items),*[mean(x[k] for x in items)for k in ('tone','emotion','clarity')],mean(map(grade,items)),sum(x['risk']==1 for x in items),sum(x['risk']==2 for x in items)]
def pref(v,w,ts=alltests):return sum(by[t,v]['rank']<by[t,w]['rank']for t in ts)
if __name__=='__main__':
 print('N',len(by))
 if len(by)!=108: print('missing tests',[t for t in alltests if(t,1)not in by]);exit()
 for ss in (alltests,alltests[:14],alltests[14:]):
  print('voice rank win top2 bottom2 tone emotion clarity weighted mild major | head to head')
  for v in voices:print(v,*[round(n,3) for n in summary(v,ss)],'|',*[pref(v,w,ss)for w in voices])
 for t in alltests:
  print(t,jobs[str(t)]['style'],*[by[t,v]['rank'] for v in voices],[(v,by[t,v]['reason'])for v in voices if by[t,v]['risk']])
