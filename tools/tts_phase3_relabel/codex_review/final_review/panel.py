from audit import *
import sys
assert len(D)==691
us=[u for u in base if issues(u) or (idx(second[u])!='9' and idx(second[u])!=D[u][0][0]) or ('transcript_mismatch' in second[u]['flags'] and idx(second[u])!='9')]
i=int(sys.argv[1])
group=us[i-1::10]
s=sys.stdin.read().strip()
if not s:
 for u in group:
  r=second[u]
  print(u,idx(base[u]),idx(r),*D[u],r['acoustic_note'],r['transcript_ja'])
else:
 lines=s.splitlines()
 assert len(lines)==len(group),(len(lines),len(group))
 items=[]
 for u,l in zip(group,lines):
  v,c,n=l.split(' ',2)
  assert u==v and re.fullmatch('[1-9][dgmrqpwbsftcx][ABX]',c) and len(n)>=5,l
  items.append(json.dumps([u,c,n],ensure_ascii=False))
 with open('panel%d.jsonl'%i,'x') as f:f.write('\n'.join(items)+'\n')
 print('ok',len(items))
