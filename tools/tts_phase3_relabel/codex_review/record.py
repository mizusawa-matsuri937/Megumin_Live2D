import sys,json
from pathlib import Path
k=sys.argv[1]
ids=Path(f'blind_{k}.txt').read_text().split()
p=Path(f'shards/shard_{k}.jsonl')
d={i['uid']:i for i in map(json.loads,p.read_text().splitlines())} if p.exists() else {}
def lookup(c,keys,vals):return dict(zip(keys,vals.split()))[c]
done=len(d)==len(ids)
for line in sys.stdin:
 if not line.strip():continue
 if line.startswith(('NEW_','OLD_')):
  uid,line=line.split(maxsplit=1)
  assert uid in ids
 else:uid=ids[len(d)]
 code,conf,flags,note=line.strip().split(maxsplit=3)
 e,i,f=code
 a,_,b=note.partition('|')
 d[uid]=dict(uid=uid,emotion=lookup(e,'nhpasyued','neutral happy proud angry sad shy surprised excited drop'),intensity=lookup(i,'lmh','low mid high'),flavor_hint=lookup(f,'dgmrqpwbsftcx','default gentle smug serious doubt puzzle wry bluff sulk fierce flustered chant exhausted'),confidence=int(conf)/100,flags=['ok'] if flags in ('-','*') else flags.split(','),neutral_anchor_candidate=flags=='*',acoustic_note=a.strip(),reviewer_note=b.strip())
p.write_text(''.join(json.dumps(d[u],ensure_ascii=False)+'\n' for u in ids if u in d))
print(k,len(d))
if len(d)==len(ids) and not done:
 base={i['uid']:i for i in map(json.loads,open('../merged_691.jsonl'))}
 for u in ids:
  x=base[u]
  def fmt(r):return '/'.join([r['emotion'],r['intensity'][0],r['flavor_hint'],','.join(r['flags'])])+('*' if r['neutral_anchor_candidate'] else '')
  print(u,fmt(d[u]),'原',fmt(x),x['transcript_ja'])
