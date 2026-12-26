import json,sys
from pathlib import Path
k=int(sys.argv[1])
t={r['uid']:r['transcript_ja'] for r in map(json.loads,open('../../merged_691.jsonl'))}
while k<=20:
 ids=Path(f'../blind_{k:02}.txt').read_text().split()
 p=Path(f'shards/shard_{k:02}.jsonl')
 cur=p.read_text().splitlines() if p.exists() else []
 if len(cur)<len(ids):break
 k+=4
else:print('DONE');exit()
lines=sys.stdin.read().strip()
if lines:
 rows=lines.split('/')
 assert len(rows)==min(5,len(ids)-len(cur)),rows
 for s in rows:
  c,n=s.strip().split(' ',1)
  assert len(c)==4 and c[0] in '123456789' and c[1] in 'lmh' and c[2] in 'dgmrqpwbsftcx' and c[3] in 'ABC',s
  cur.append(json.dumps([ids[len(cur)],c,n],ensure_ascii=False))
 p.write_text('\n'.join(cur)+'\n')
 if len(cur)==len(ids):
  k+=4
  if k>20:print('DONE');exit()
  ids=Path(f'../blind_{k:02}.txt').read_text().split()
  cur=[]
print(json.dumps([[u,t[u]] for u in ids[len(cur):len(cur)+5]],ensure_ascii=False))
