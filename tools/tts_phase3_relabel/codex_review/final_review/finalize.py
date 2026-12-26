"""Run python3 -B finalize.py inside final_review. No WAV access."""
from audit import *
import csv
from collections import Counter
assert len(D)==691 and len(list(Path('shards').glob('*.jsonl')))==94
P={}
for i in range(1,11):
 for u,c,n in read(f'panel{i}.jsonl'):
  assert u not in P and re.fullmatch('[1-9][dgmrqpwbsftcx][ABX]',c)
  P[u]=(c,n.replace('红莲铁槌','绯红铁槌'))
assert len(P)==217 and set(P)=={u for u in base if issues(u) or (idx(second[u])!='9' and (idx(second[u])!=D[u][0][0] or 'transcript_mismatch' in second[u]['flags']))}
A='neutral_anchor_candidate'
keys=['emotion','intensity','flavor_hint','flags','instruct',A]
def instruct(e,f):
 if e=='drop':return ''
 if f=='exhausted':return 'Exhausted, weak, breathy, and slow voice.'
 if f=='gentle' and e in ('neutral','happy','sad'):return 'Warm, gentle, and reassuring soft voice.'
 if e=='neutral' and f in ('serious','doubt'):return 'Calm, serious, and focused tone.'
 if e=='angry' and f=='sulk':return 'Pouty, annoyed, and complaining tone.'
 if e=='angry' and f=='fierce':return 'Low, sharp, stern, and intimidating tone.'
 return dict(neutral='Calm, steady, natural conversational tone.',happy='Cheerful, bright, and lively tone.',proud='Confident, smug, and boastful tone.',angry='Sharp, indignant, and angry tone.',sad='Soft, downcast, and sad tone.',shy='Shy, hesitant, and slightly flustered soft voice.',surprised='Startled, surprised, and quick-paced tone.',excited='Very excited, dramatic, and energetic shouting tone.')[e]
def new(i):return f'NEW_{i:03}'
top=list(map(new,[218,221,247,216,280]))
volume=dict(l='轻',m='中',h='响')
categories=['待核台词','待定情绪或片段','剔除','暂缓选用','响度相反','中等响度','严格匹配']
notes={138:'尾音是否被截断',155:'歌声后的助词听作「を」，底稿为「よ」',250:'雪与有希同音，需查场景才能确定写法',371:'限界与現界同音，咏唱语境可能是現界',626:'两轮均指出开头未闻「はあ」',671:'末尾「ほら」是否被截断',537:'对白夹三拍哼唱，整句暂不选用',679:'与683高度相似，保留本版进候选',683:'与679长音近似，保留标签，候选仅选679',472:'与708中段不同，优先选含最強的长版',708:'与472尾段接近，仅长版进候选',504:'先手必勝占重心，末尾弱声反差大',596:'开头训人占主导，结尾惊慌另起',474:'前段高声报号，后段脱力，暂缓整句'}
notes={new(i):n for i,n in notes.items()}
hold=set(map(new,[383,474,504,537,586,596,683,708,250,371,300,385,549,158,332,340,345,347,391,398,423,467,470,484,492,521,542,589,688,5]))|{'OLD_002','OLD_015'}
out={};group={};log=[]
for u,r2 in second.items():
 c,n=D[u];v=c[1];r=r2.copy()
 vote,reason=P.get(u,(c[0]+c[2:],n))
 e,f=E[int(vote[0])-1],F['dgmrqpwbsftcx'.index(vote[1])]
 if idx(r2)=='9':e,f='drop','default'
 assert (e=='drop')==(idx(r2)=='9')
 fs=r2['flags'][:]
 if u in ('NEW_155','NEW_626') and 'transcript_mismatch' not in fs:fs=[s for s in fs if s!='ok']+['transcript_mismatch']
 if e=='drop':g=2
 elif 'transcript_mismatch' in fs:g=0
 elif vote[-1]=='X' or u in ('NEW_138','NEW_671'):g=1
 elif u in hold:g=3
 elif v=='m':g=5
 elif (e in ('neutral','happy','sad','shy'))==(v=='l'):g=6
 else:g=4
 if g==6 and ('shouting' in fs and v=='l' or 'whisper' in fs and v=='h'):g=3
 group[u]=g
 confidence=(r2['confidence'] if g==2 else {'A':.94,'B':.86,'X':.67}[vote[-1]])
 if g==0:confidence=min(confidence,.80)
 if g==1:confidence=min(confidence,.74)
 verified=g>=2
 anchor=r2[A] and e=='neutral' and f=='default' and fs==['ok'] and g in (5,6) and c[-1]=='A'
 r.update(emotion=e,flavor_hint=f,intensity=dict(l='low',m='mid',h='high')[v],flags=fs,instruct=instruct(e,f),confidence=confidence,verified=verified,neutral_anchor_candidate=anchor)
 r['edited']=any(r[k]!=base[u][k] for k in keys)
 r['acoustic_note']=f'【{volume[v]}】{n}。二轮记录：'+r2['acoustic_note']
 if g==2:summary=r2['reviewer_note']
 else:
  parts=[reason] if u in P else []
  if g==0:parts.append(r2['acoustic_note'] if u not in notes else '')
  if u in notes:parts.append(notes[u])
  if g==3 and u not in notes:parts.append('语气不够单一或片段有风险，整句暂不选用')
  if g==4:parts.append('听感与目标响度相反，保留情绪，排除出严格候选')
  if g==5:parts.append('中等响度，仅作备选')
  if not parts and r['edited']:parts=[n]
  summary='。'.join(x.rstrip('。') for x in parts if x)
 r['reviewer_note']=summary
 out[u]=r
 log.append([u,base[u]['emotion'],r2['emotion'],E[int(c[0])-1],n,volume[v],e,c[-1],P.get(u,('',''))[1],categories[g],summary])
assert len(out)==691 and list(out)==list(base) and all(out[u][A] for u in top)
flags=set('ok imitation singing clipping bgm multi_speaker laughter sigh breathy stutter whisper shouting crying exasperated transcript_mismatch'.split())
for u,r in out.items():
 assert list(r)==list(second[u]) and len(r)==18 and r['emotion'] in E and r['flavor_hint'] in F and r['intensity'] in ['low','mid','high']
 assert all(type(r[k]) is bool for k in ('verified','edited',A)) and 0<=r['confidence']<=1
 assert r['flags'] and len(set(r['flags']))==len(r['flags']) and set(r['flags'])<=flags and ('ok' not in r['flags'] or r['flags']==['ok'])
 assert not r[A] or (3<=r['duration_s']<=6 and r['flags']==['ok'] and r['emotion']=='neutral' and r['flavor_hint']=='default' and r['confidence']>=.85)
 assert all(r[k]==base[u][k] for k in ['uid','transcript_ja','rel_path','duration_s','old_note','old_emotion','near_dup_with'])
 assert r['verified'] or r['reviewer_note']
def dump(rows):return ''.join(json.dumps(r,ensure_ascii=False)+'\n'for r in rows)
stem='codex_reviewed_691'
Path(stem+'.jsonl').write_text(dump(out.values()))
assert read(stem+'.jsonl')==list(out.values())
with open(stem+'.csv','w',encoding='utf-8-sig',newline='')as fp:
 w=csv.DictWriter(fp,list(next(iter(out.values()))));w.writeheader()
 for r in out.values():w.writerow({k:'|'.join(v) if k=='flags' else json.dumps(v) if type(v)==bool else v for k,v in r.items()})
with open(stem+'.csv',encoding='utf-8-sig',newline='')as fp:
 for r,x in zip(csv.DictReader(fp),out.values(),strict=True):
  r['flags']=r['flags'].split('|')
  for k in ('confidence','duration_s','verified','edited',A):r[k]=json.loads(r[k])
  assert r==x
with open('decisions.csv','w',encoding='utf-8-sig',newline='')as fp:
 w=csv.writer(fp);w.writerow('UID 首轮 二轮 三轮独立 三轮听感 感知响度 最终 听审把握 仲裁理由 选用分组 备注'.split());w.writerows(log)
strict=[r for u,r in out.items() if group[u]==6]
assert set(r['emotion'] for r in strict)==set(E[:-1])
assert all(r['verified'] and r['intensity']==('low' if r['emotion'] in ('neutral','happy','sad','shy') else 'high') and not set(r['flags'])&set('imitation singing multi_speaker transcript_mismatch bgm clipping'.split())for r in strict)
Path('strict_candidates.jsonl').write_text(dump(strict))
order=sorted([u for u in out if not out[u]['verified']],key=lambda u:(group[u],out[u]['confidence'],u))
print(Counter(group.values()),len(order),Counter(r['emotion']for r in strict))
print('anchors',[u for u in out if out[u][A]])
print('pending',order)
def diff(a,k=None):return sum(r[k]!=a[u][k] if k else any(r[j]!=a[u][j] for j in keys) for u,r in out.items())
def link(u):return f'[{u}](../../../../Megumin_Dataset_Verified/colab_bundle/wavs_24k/{u}.wav)'
def table(cols,rows):
 return '\n'.join('| '+' | '.join(str(x).replace('|','／') for x in row)+' |' for row in [cols,['---']*len(cols),*rows])
tot=Counter(group.values())
def count(e,g=None):return sum(r['emotion']==e and (g is None or group[u]==g) for u,r in out.items())
def matrix(label,src):
 return table([label+' → 定稿',*E,'计'],[[e,*[sum(src[u]['emotion']==e and r['emotion']==t for u,r in out.items()) for t in E],sum(r['emotion']==e for r in src.values())]for e in E]+[['合计',*[count(e) for e in E],len(out)]])
m=['# 惠惠日语语音第三轮终审',f'**691 条，待人工 {len(order)} 条，共 {sum(out[u]["duration_s"] for u in order)/60:.2f} 分钟。** [打开独立审核页](round3_review.html) 默认只显示待核项。[全量 JSONL](codex_reviewed_691.jsonl) · [全量 CSV](codex_reviewed_691.csv) · [逐条依据](decisions.csv) · [严格候选](strict_candidates.jsonl)',
'## 这次怎样取舍',
f'保留上一对话已有的 220 条三轮记录，另有开场 3 条校验。余下 468 条由 94 个独立听审批次结合原声与台词完成。691 个 UID 唯一，未登记跳过或失败。另由 10 组根据已有听感与台词对 217 条作文字仲裁，没有再次读取音频。未合入浏览器里未导出的人工标注。',
f'相对二轮有 {diff(second)} 条可编辑标注变化，主情绪变化 {diff(second,"emotion")} 条。相对首轮有 {diff(base)} 条标为 edited，主情绪变化 {diff(base,"emotion")} 条。verified 表示本轮机器复核已有取舍，含剔除和暂缓项，不代表人工确认或可以全部用于训练。置信度是分档评估值。原声与底稿未改。',
'轻声、常规、响亮来自第三轮主观听感，对应 intensity 的 low、mid、high。激昂宣战、持续攀高的欢呼和咏唱优先归 excited，自夸报号归 proud。明确的高声哭诉、轻声抱怨仍按语义归类。未用分贝阈值，也未做增益或合成测试。',
'## 选用范围',
table(['类别','总计','严格匹配','中等响度','响度相反','暂缓','待核','剔除'],[[e,count(e),count(e,6),count(e,5),count(e,4),count(e,3),count(e,0)+count(e,1),count(e,2)]for e in E]+[['合计',691,tot[6],tot[5],tot[4],tot[3],len(order),tot[2]]]),
f'严格候选仅留 neutral、happy、sad、shy 的轻声，以及 proud、angry、surprised、excited 的响声。共 {tot[6]} 条，保留全量表字段。happy 与 shy 数量少，属于偏重高燃的候选清单，未经类别平衡。中等响度可作补充。暂缓包括句内反转、发音异常、近重复、语气混杂或文字待考。所有候选均为静态快照。',
'## 终审清单']
for i in (0,1):
 m.extend([f'### {i+1}. {categories[i]}（{tot[i]} 条）',table(['原声','判断','日文底稿','要核对的地方'],[[link(u),out[u]['emotion'],out[u]['transcript_ja'],out[u]['reviewer_note']] for u in order if group[u]==i])])
m+=['## 日常本音参考前五名','均为 neutral / default，3–6 秒且无特殊标记。优先轻声，其余按原推荐和本轮记录取舍，中等响度的参考音不纳入严格轻声清单。',
table(['排序','原声','秒','依据'],[[i,link(u),out[u]['duration_s'],out[u]['acoustic_note']]for i,u in enumerate(top,1)]),
'## 情绪迁移',matrix('二轮',second),matrix('首轮',base),
'## 重复对听附表','[二轮的 48 对及补充配对记录](../codex_audit_report.md#重复对听附表)继续保留。沿用 22 条带提示音旧版及 6 条模仿或叠声的剔除意见。NEW_679 与 NEW_683 演绎接近，严格候选只取 679。NEW_472 与 NEW_708 文本不同，候选只取长版 472。未认定两组是相同文件。',
'## 复现和导入','在本目录运行 `python3 -B finalize.py` 后运行 `node check.cjs`。独立页与旧页分开保存进度。请用「合并二轮人工修改」读入二轮页面导出的 JSONL，普通导入会覆盖对应 UID。原始 review.html 导入后再导出时会恢复首轮 confidence 和 acoustic_note，独立页保留这两项。']
Path('codex_audit_report.md').write_text('\n\n'.join(m)+'\n')
print('diff',diff(second),diff(second,'emotion'),diff(base),diff(base,'emotion'),[count(e)for e in E])
page=Path('../round2_review.html').read_text()
def change(a,b):
 global page
 assert a in page,a[:65]
 page=page.replace(a,b)
def js(data):return json.dumps(data,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c')
change('../review_data.js','../../review_data.js')
change('../merged_691.jsonl','../../merged_691.jsonl')
change('../../../Megumin_Dataset_Verified','../../../../Megumin_Dataset_Verified')
change('megumin_codex_round2_review_v1','megumin_codex_round3_review_v1')
change('已载入第二轮 · 已修改相对第一轮计算 · 进度独立保存','独立进度 · 修改相对首轮 · 候选筛选为三轮快照')
change('第二轮终审','第三轮终审')
change('二轮结果','三轮结果')
change('二轮听感与首轮对照','听感与首轮对照')
change('human_reviewed_691','round3_human_reviewed_691')
change('重点必看','全部风险标记')
change('待优先审核','全部提示')
change('终审前四组','待核台词')
change('auditOrder.get(r.uid)<60','auditOrder.get(r.uid)<'+str(tot[0]))
change('<button id="btnImport">导入 JSONL</button>','<button id="btnMerge">合并二轮人工修改</button><input type="file" id="fileMerge" accept=".jsonl,.txt" class="hidden" /><button id="btnImport">覆盖导入 JSONL</button>')
change('  function bindControls() {',Path('merge-human.js').read_text()+'''
  function bindControls() {
    $("btnMerge").addEventListener("click", ()=>$("fileMerge").click());
    $("fileMerge").addEventListener("change", async e=>{
      const file=e.target.files[0];
      if(!file)return;
      try{ mergeHuman(await file.text()); }
      catch(err){showToast("合并失败 "+err.message);}
      finally{e.target.value="";}
    });''')
change('          importJsonlText(String(reader.result || ""));','          if(confirm("覆盖文件中对应 UID 的审核进度？二轮人工记录请用合并按钮。")) importJsonlText(String(reader.result || ""));')
change('      ["audit_first",','      ["strict","严格候选 ('+str(tot[6])+')"],\n      ["opposite","响度相反 ('+str(tot[4])+')"],\n      ["midlevel","中等备选 ('+str(tot[5])+')"],\n      ["audit_first",')
change('      if (filterMode === "audit_first"', '''      if (filterMode === "strict" && selection[r.uid]!==6) continue;
      if (filterMode === "opposite" && selection[r.uid]!==4) continue;
      if (filterMode === "midlevel" && selection[r.uid]!==5) continue;
      if (filterMode === "audit_first"''')
for line in page.splitlines():
 if line.startswith('  const roundTwo = '):
  edit=keys+['verified','reviewer_note']
  change(line,'  const roundTwo = '+js({u:{k:r[k] for k in edit+['confidence','acoustic_note']} for u,r in out.items()})+';\n  const priorReview = '+js({u:{k:r[k]for k in edit}for u,r in second.items()})+';\n  const selection = '+js(group)+';')
 if line.startswith('  const auditOrder = '):change(line,'  const auditOrder = new Map('+js(order)+'.map((uid,i)=>[uid,i]));')
Path('round3_review.html').write_text(page)
