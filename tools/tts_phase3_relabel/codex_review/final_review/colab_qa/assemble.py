"""Build Colab manifests from the untouched human review and the audio QA sidecars."""
from pathlib import Path
import sys
sys.dont_write_bytecode=True
from payload.recipe import counts, PROMPTS
import json,csv,hashlib,collections
BASE=Path(__file__).resolve().parent
P=BASE/'payload'
A=P/'audit'
A.mkdir(exist_ok=True,parents=True)
def read(path):
 return list(map(json.loads,(BASE/path).read_text().splitlines()))
def by_uid(rows):
 d={r['uid']:r for r in rows}
 assert len(d)==len(rows)
 return d
def write(p,rows):
 content=''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in rows)
 if not p.exists() or p.read_text()!=content:p.write_text(content)
 assert read(p)==rows
hfile=BASE/'../human_review/round3_human_reviewed_691.jsonl'
assert hashlib.sha256(hfile.read_bytes()).hexdigest()=='badd1c4951dc2ad4351f600f8e39ddf575f731931516211ada7b21a6977463ac'
h=by_uid(read(hfile))
assert len(h)==691 and all(x['verified']for x in h.values())
keep={u:r for u,r in h.items() if r['emotion']!='drop'}
assert len(keep)==661
wav=by_uid(read('wav_index.jsonl'))
strict=set(by_uid(read('../strict_candidates.jsonl')))
groups={r['UID']:r['选用分组'] for r in csv.DictReader((BASE/'../decisions.csv').open(encoding='utf-8-sig'))}
trans=by_uid(sum([read(f'trans{i}.jsonl')for i in range(1,5)],[]))
assert len(trans)==15 and trans.keys()=={u for u,r in keep.items()if 'transcript_mismatch' in r['flags']}
cuts=by_uid(read('segments.jsonl'))
check=by_uid(read('cutcheck.jsonl'))
assert cuts.keys()==check.keys() and len(cuts)==5
assert {u for u,r in check.items() if not r['pass']}=={'NEW_608_a'}
for u,s in cuts.items():
 if check[u]['pass']:assert s['text']==check[u]['text']
 s['cut_audit']=check[u]
 s['start_s']=s['start_sample']/24000
 s['end_s']=s['end_sample']/24000
 assert s['end_sample']-s['start_sample']==wav[u]['frames']
# Reconcile the isolated vocative with the neighbouring line and cast listing.
cuts['NEW_608_a']['text']='あるえ！あっ！'
cuts['NEW_608_a']['decision']='切片慢听可辨三拍。同场有 Arue 的 12 个文件，紧接着是对受伤同伴的追问，采用项目人名写法「あるえ」。'
cuts['NEW_608_b']['intensity']='low'
cuts['NEW_608_b']['decision']='独立听审确认低声哭腔，整段 RMS 比前后分别低约 6.6 和 7.2 dB。'
trans['NEW_608']['reason']+=' '+cuts['NEW_608_a']['decision']
trans['NEW_608']['text']=''.join(r['text']for r in cuts.values()if r['source']=='NEW_608')
for src in ('NEW_016','NEW_608'):
 parts=[s for s in cuts.values() if s['source']==src]
 assert ''.join(r['text']for r in parts)==trans[src]['text']
 assert parts[0]['start_sample']==0 and all(a['end_sample']==b['start_sample']for a,b in zip(parts,parts[1:]))
 assert [r['emotion']for r in parts]==(['excited','sad'] if src=='NEW_016' else ['excited','sad','excited'])
for u,r in trans.items():
 r['before']=h[u]['transcript_ja']
 assert r['text']!=r['before']
# The cry has conflicting lexical readings across previous auditions.
trans['NEW_351']['uncertain']=True
trans['NEW_351']['reason']+=' 旧记录另有「寂しくとも」等读法，保留实听版，默认清单不使用。'
uncertain={u for u,r in trans.items() if r['uncertain']}
assert uncertain=={'NEW_019','NEW_331','NEW_351','NEW_694'}
write(A/'transcripts.jsonl',list(trans.values()))
write(A/'segments.jsonl',list(cuts.values()))
write(A/'wav_index.jsonl',list(wav.values()))
write(A/'excluded.jsonl',[dict(uid=u,reason=r['reviewer_note'],flags=r['flags'])for u,r in h.items() if u not in keep])
root='/content/megumin_data/wavs_24k/'
ref='NEW_218'
assert h[ref]['neutral_anchor_candidate'] and ref in strict
samples=[];log=[]
def add(uid,source):
 r=keep[source]; s=cuts.get(uid)
 if s:
  e=s['emotion'];level=s['intensity'];t=s['text']
  flavor='exhausted' if uid=='NEW_016_b' else 'default'
  ins={'excited':'Very excited, dramatic, and energetic shouting tone.','sad':'Soft, downcast, and sad tone.'}[e]
  if flavor=='exhausted': ins='Exhausted, weak, breathy, and slow voice.'
 else:
  e=r['emotion'];level=r['intensity'];flavor=r['flavor_hint'];ins=r['instruct']
  t=trans[uid]['text'] if uid in trans else r['transcript_ja']
  assert abs(wav[uid]['frames']/24000-r['duration_s'])<.002
 assert t.strip() and ins and ins in {x['instruct']for x in keep.values()}
 target='low' if e in ('neutral','happy','sad','shy') else 'high'
 if uid in uncertain:group='读音有歧义'
 elif uid in ('NEW_138','NEW_439','NEW_671','NEW_387','NEW_380','NEW_628','NEW_725') or groups[source]=='暂缓选用':group='片段或语气风险'
 elif level==target:group='严格匹配'
 elif level=='mid':group='中等响度'
 else:group='响度相反'
 samples.append(dict(uid=uid,audio=root+uid+'.wav',text=t,ref_audio=root+ref+'.wav',language='Japanese',speaker='megumin',instruct=ins,emotion=e,intensity=level,flavor_hint=flavor,duration_s=round(wav[uid]['frames']/24000,6)))
 log.append(dict(uid=uid,source=source,decision=group,emotion=e,intensity=level,source_flags=r['flags'],human_note=r['reviewer_note'] if source in ('NEW_016','NEW_608') else '',text=t))
for u in keep:
 if u in ('NEW_016','NEW_608'):
  for v,s in cuts.items():
   if s['source']==u:add(v,u)
 else:add(u,u)
assert len(samples)==len(wav)==664 and by_uid(samples).keys()==wav.keys()
sel=by_uid(log)
main=[r for r in samples if sel[r['uid']]['decision']=='严格匹配']
expanded=[r for r in samples if sel[r['uid']]['decision'] in ('严格匹配','中等响度')]
assert strict|cuts.keys()<=by_uid(main).keys()
assert len({r['emotion']for r in main})==8
assert not (by_uid(expanded).keys()&uncertain)
write(P/'qwen3_train_raw.jsonl',main)
write(P/'qwen3_expanded.jsonl',expanded)
write(P/'qwen3_all.jsonl',samples)
write(A/'decisions.jsonl',log)
with (A/'selection.csv').open('w',encoding='utf-8-sig',newline='') as f:
 w=csv.DictWriter(f,fieldnames=list(log[0]));w.writeheader()
 for row in log:w.writerow(dict(row,source_flags='|'.join(row['source_flags'])))
stats={}
for name,rows in [('strict',main),('expanded',expanded),('all',samples)]:
 stats[name]=dict(count=len(rows),seconds=round(sum(wav[r['uid']]['frames']for r in rows)/24000,4),emotions=collections.Counter(r['emotion']for r in rows))
 hist=counts(rows)
 if name in ('expanded','all'):
  assert len(hist)==13 and min(hist.values())>0
 else:
  assert [k for k,v in hist.items() if not v]==[PROMPTS['happy']]
 stats[name]['instruct']=hist
 print(name,len(rows),sum(n>0 for n in hist.values()),'of 13')
stats['default_profile']='expanded'
stats['strict']['warning']='历史档缺少 Cheerful，覆盖 12/13。'
stats['groups']=collections.Counter(r['decision'] for r in log)
print(stats['groups'])
(P/'summary.json').write_text(json.dumps(stats,indent=2,ensure_ascii=False)+'\n')

readme=P/'README.md'
head=readme.read_text().split('## 指令分布')[0].rstrip()
table=['## 指令分布','','strict 为历史档，缺少 Cheerful。下表为留出验证和过采样前的计数。','','| instruct | expanded 默认 | strict | all |','|---|---:|---:|---:|']
for prompt in PROMPTS.values():
 table.append('| '+prompt+' | '+' | '.join(str(stats[n]['instruct'][prompt]) for n in ('expanded','strict','all'))+' |')
readme.write_text(head+'\n\n'+'\n'.join(table)+'\n')
