import json,re,pathlib
from pathlib import Path
base=[json.loads(l) for l in open('../merged_691.jsonl')]
uids=[i['uid'] for i in base]
assert len(set(uids))==len(uids)==691
groups={u:{u} for u in uids}
pairs=set()
for i in base:
 u=i['uid']
 assert (Path('../../../Megumin_Dataset_Verified/colab_bundle/wavs_24k')/(u+'.wav')).is_file()
 for v in re.findall(r'(?:OLD|NEW)_\d+',i['near_dup_with']):
  pairs.add(tuple(sorted((u,v))))
  g=groups[u]|groups[v]
  for w in g:groups[w]=g
print(len(pairs))
gs=sorted(set(tuple(sorted(g)) for g in groups.values()),key=lambda g:(-len(g),g))
print([g for g in gs if len(g)>2])
sh=[[] for i in range(20)]
for g in gs:min(sh,key=len).extend(g)
for n,s in enumerate(sh,1):
 assert 34<=len(s)<=35
 Path(f'blind_{n:02}.txt').write_text(' '.join(s)+'\n')
print(*map(len,sh))
