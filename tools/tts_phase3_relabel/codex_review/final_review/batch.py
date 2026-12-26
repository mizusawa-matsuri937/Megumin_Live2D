import json,sys,re
from pathlib import Path
k=int(sys.argv[1])
t={r['uid']:r['transcript_ja'] for r in map(json.loads,open('../../merged_691.jsonl'))}
done=[u for p in [Path('gate.jsonl'),*Path('../round3/shards').glob('*.jsonl')] for u,c,n in map(json.loads,p.open())]
assert len(done)==len(set(done))==223 and set(done)<=t.keys()
ids=[u for u in t if u not in done]
chunks=[ids[i:i+5] for i in range(0,len(ids),5)]
if k==0:
 for i,chunk in enumerate(chunks,1):Path(f'ids_{i:02}.txt').write_text(' '.join(chunk)+'\n')
 print(len(chunks));exit()
ids=chunks[k-1]
assert ids==Path(f'ids_{k:02}.txt').read_text().split()
p=Path(f'shards/shard_{k:02}.jsonl')
if p.exists():print('DONE');exit()
s=sys.stdin.read().strip()
if not s:print(json.dumps([[u,t[u]]for u in ids],ensure_ascii=False));exit()
rows=s.split('/')
assert len(rows)==len(ids),rows
out=[]
for u,row in zip(ids,rows):
 c,n=row.strip().split(' ',1)
 assert re.fullmatch('[1-9][lmh][dgmrqpwbsftcx][ABC]',c) and len(n)>=4,row
 out.append(json.dumps([u,c,n],ensure_ascii=False))
with p.open('x') as f:f.write('\n'.join(out)+'\n')
print('DONE',k,len(out))
