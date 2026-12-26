import json,collections,re
from pathlib import Path
def read(p):return list(map(json.loads,Path(p).open()))
base={r['uid']:r for r in read('../../merged_691.jsonl')}
second={r['uid']:r for r in read('../codex_reviewed_691.jsonl')}
assert len(base)==691 and list(base)==list(second)
E='neutral happy proud angry sad shy surprised excited drop'.split()
F='default gentle smug serious doubt puzzle wry bluff sulk fierce flustered chant exhausted'.split()
def idx(r):return str(E.index(r['emotion'])+1)
D={}
for p in [Path('gate.jsonl'),*sorted(Path('../round3/shards').glob('*.jsonl')),*sorted(Path('shards').glob('*.jsonl'))]:
 rows=read(p)
 ids=Path('ids_'+p.stem[-2:]+'.txt') if p.parent==Path('shards') else (Path('../blind_'+p.stem[-2:]+'.txt') if p.name!='gate.jsonl' else None)
 if ids:assert [r[0]for r in rows]==ids.read_text().split()[:len(rows)] and (p.parent!=Path('shards') or len(rows)==len(ids.read_text().split()))
 for u,c,n in rows:
  assert u in base and u not in D and re.fullmatch('[1-9][lmh][dgmrqpwbsftcx][ABC]',c) and n
  D[u]=c,n
def issues(u):
 c,n=D[u];b=second[u];a=base[u]
 return idx(b)!='9' and (c[-1]=='C' or c[0]=='9' or c[0]!=idx(b) and (c[-1]=='B' or c[0]!=idx(a)) or c[0] in '1256' and c[1]=='h' or c[0] in '3478' and c[1]=='l')
if __name__=='__main__':
 print(len(D),collections.Counter(c[-1] for c,n in D.values()),sum(map(issues,D)))
 for u in list(base):
  if u in D and issues(u):print(u,idx(base[u]),idx(second[u]),*D[u],second[u]['acoustic_note'],second[u]['transcript_ja'][:40])
