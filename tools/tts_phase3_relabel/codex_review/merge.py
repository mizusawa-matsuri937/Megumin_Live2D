"""Run with python3 -B merge.py from codex_review. Sources remain read-only."""
import os,json,re,csv,collections
from pathlib import Path
os.chdir(Path(__file__).resolve().parent)
from see import a,base,anc
from collections import Counter,defaultdict
def read(p):return list(map(json.loads,open(p,encoding='utf8')))
assert len(read('../merged_691.jsonl'))==len(base)==691
assert len(list(Path('shards').glob('shard*.jsonl')))==20
keys=[]
for k in range(1,21):
 ids=Path(f'blind_{k:02}.txt').read_text().split()
 assert 34<=len(ids)<=35 and ids==[i['uid'] for i in read(f'shards/shard_{k:02}.jsonl')]
 keys.extend(ids)
assert len(keys)==len(set(keys))==len(a)==691 and set(keys)==set(a)==set(base)
E='neutral happy proud angry sad shy surprised excited drop'.split()
F='default gentle smug serious doubt puzzle wry bluff sulk fierce flustered chant exhausted'.split()
flags='ok imitation singing clipping bgm multi_speaker laughter sigh breathy stutter whisper shouting crying exasperated transcript_mismatch'.split()
A='neutral_anchor_candidate'
fields='uid emotion intensity flavor_hint instruct flags confidence neutral_anchor_candidate acoustic_note old_emotion old_note transcript_ja duration_s rel_path near_dup_with verified edited reviewer_note'.split()
def instruct(e,f):
 if e=='drop':return ''
 if f=='exhausted':return 'Exhausted, weak, breathy, and slow voice.'
 if f=='gentle' and e in ('neutral','happy','sad'):return 'Warm, gentle, and reassuring soft voice.'
 if e=='neutral' and f in ('serious','doubt'):return 'Calm, serious, and focused tone.'
 if e=='angry' and f=='sulk':return 'Pouty, annoyed, and complaining tone.'
 if e=='angry' and f=='fierce':return 'Low, sharp, stern, and intimidating tone.'
 return dict(neutral='Calm, steady, natural conversational tone.',happy='Cheerful, bright, and lively tone.',proud='Confident, smug, and boastful tone.',angry='Sharp, indignant, and angry tone.',sad='Soft, downcast, and sad tone.',shy='Shy, hesitant, and slightly flustered soft voice.',surprised='Startled, surprised, and quick-paced tone.',excited='Very excited, dramatic, and energetic shouting tone.')[e]
def new(n):return f'NEW_{n:03}'
def old(n):return f'OLD_{n:03}'
def patch(n,**kw):a[new(n)].update(kw)
# 二次交叉对听后的裁决。分片保留独立听感。
extra={53:117,70:125,105:693,118:53,136:47}
targets={38:697,40:113,43:692,50:699,63:46,68:42,71:32,84:49,93:132,97:144,111:694,122:710,123:135,144:191,146:195,149:698,150:691,**extra}
for i,j in targets.items():
 x=a[old(i)]
 if i in extra:
  x.update(emotion='drop',confidence=.97,flavor_hint='default',reviewer_note=f'与{new(j)}同演绎，旧版有提示音，'+('两条都疑似模仿，均舍' if i==53 else f'留{new(j)}'))
  a[new(j)]['reviewer_note']=('与OLD_053一样是幼细模仿声，均舍' if i==53 else f'与{old(i)}同演绎，本条没有起始提示音，留此版')
 assert x['emotion']=='drop' and (a[new(j)]['emotion']!='drop' or j==117)
patch(322,emotion='drop',flags=['imitation','stutter'],flavor_hint='default',confidence=.86,reviewer_note='前后两种音色，建议舍去或只取前句')
patch(351,acoustic_note='声音从发颤变成哭喊，结尾更像「寂しかとも」，不似「寂しくって」')
patch(608,acoustic_note='首声拖长，像在喊「あるえ」也可能是「あれ」，随后哭喘，后段紧咬质问',reviewer_note='请核首呼，哭和怒以哪种为主也需终审')
patch(455,flavor_hint='serious',neutral_anchor_candidate=False,confidence=.81,acoustic_note='开头刻意咬重、延期收得硬，后句平缓说明，有严肃感但威胁感弱')
patch(673,neutral_anchor_candidate=False,flavor_hint='serious',confidence=.85,acoustic_note='違います短硬，后半明显压低声线，尾音悬着，偏严肃')
patch(735,emotion='angry',flavor_hint='sulk',confidence=.82,acoustic_note='前段急促否认，后句刻意咬重何着，音调向上顶，像在气鼓鼓地辩解')
patch(521,emotion='angry',flavor_hint='wry',confidence=.79,acoustic_note='提到名字后换气，本当に刻意挑高，后句越说越轻，带无奈吐槽感')
patch(583,flavor_hint='puzzle',confidence=.80,acoustic_note='あれ拖长，稍停后试探着问，略显尴尬，未听出明显挖苦')
patch(380,emotion='sad',confidence=.79,acoustic_note='两段都挤着气声，叫完名字明显喘气，尾句虽扬起但声音比前段更虚')
patch(388,emotion='sad',flavor_hint='exhausted',confidence=.81,acoustic_note='前两段长停拖气，叫名字时更低更虚，末句才勉强抬高邀请')
patch(694,flags=[v for v in a[new(694)]['flags'] if v!='ok']+['transcript_mismatch'],acoustic_note='两次急吸气后喊至高点，最后更像闭口「んふっ」，请核「へっ」')
patch(414,acoustic_note='开头伸长，完璧处突然提亮，带点自得')
patch(504,reviewer_note='前得意后脱力，主调待定，建议拆开')
patch(19,reviewer_note='与三条常规喊法节奏不同，核字后再留')
for i,note in {392:'最后多了独立的って，和单喊版分留',503:'起头另有高声惊叫，和单喊版分留',466:'比679和683更沙、更用力，可独立留',679:'和683高度相似，暂留本条，需确认是否同源',683:'比679起音略硬，但长音和收尾极近，若同源优先留679',107:'独立短句，结尾无よ，与265分留',265:'前段另有宣言，收在よ，与107分留',708:'与472中段不同，尾段很近，核实有无共用片段',472:'比708多最強一段，尾段相近，优先留完整版'}.items():patch(i,reviewer_note=note)
for i in (679,683,708,472):patch(i,confidence=.81)
for u,r in a.items():
 if not 3<=base[u]['duration_s']<=6:r[A]=False
 if r['flags']!=base[u]['flags'] and set(r['flags'])==set(base[u]['flags']):r['flags']=base[u]['flags']
 r['acoustic_note']=r['acoustic_note'].replace('完全同步感','停连一致').replace('完全同步','听来一致')
top=[new(i) for i in (219,218,221,247,216)]
risk={new(i) for i in (524,509,547,435,528,538,656,499,300,345,391,158,504,383,484,596,215,224,242,394,398,410,470,527,566,574,586,628,449,467,423,474,340,459,347,332,88,679,683,708,472)}|{old(i) for i in (2,14,15)}
groups=['剔除与冗余','转写与非对白','重复取舍','锚点变动','句内变化与片段风险','情绪改判','语气改判','低置信边界']
review=defaultdict(list)
out={}
for u,b in base.items():
 r=dict(b,**a[u])
 e,f=r['emotion'],r['flavor_hint']
 r['instruct']=instruct(e,f)
 changed=[k for k in ['emotion','flavor_hint',A,'intensity','flags','instruct'] if r[k]!=b[k]]
 r['edited']=bool(changed)
 core=e!=b['emotion'] or f!=b['flavor_hint'] or r[A]!=b[A]
 warn=set(r['flags']+b['flags'])&set('singing imitation multi_speaker clipping bgm transcript_mismatch'.split())
 reason=0 if 'drop' in (e,b['emotion']) else 1 if warn or u in (new(435),new(391),new(347)) else 2 if u in [new(i) for i in (679,683,708,472)] else 3 if r[A]!=b[A] else 4 if u in risk or (r['reviewer_note'] and not b['near_dup_with'] and u not in (new(47),new(53),new(125),new(693))) else 5 if e!=b['emotion'] else 6 if f!=b['flavor_hint'] else 7 if r['confidence']<.85 else None
 r['verified']=reason is None
 if not r['verified']:review[reason].append(u)
 detail=r['reviewer_note'].strip('。')
 if not r['verified'] or detail:
  note=r['acoustic_note'].strip('。')
  if r[A]!=b[A]:detail+=('，' if detail else '')+('可增选日常本音' if r[A] else '不宜作日常锚点')
  elif not detail and reason==0:detail='建议剔除'
  elif not detail and reason==7:detail='边界仍需复听'
  elif not detail and reason==4:detail='请核主调或切段'
  elif not detail and reason in (5,6):detail='建议改为 '+(e if reason==5 else f)
  r['reviewer_note']=note+'。'+(detail+'。' if detail else '')
 assert not (r['verified'] and (core or warn or r['confidence']<.85 or e=='drop' or u in risk))
 assert r['verified'] or r['reviewer_note']
 out[u]={k:r[k] for k in fields}
def validate(rows):
 assert len(rows)==691 and [r['uid'] for r in rows]==list(base)
 for r in rows:
  u=r['uid']
  assert list(r)==fields and r['emotion'] in E and r['flavor_hint'] in F and r['intensity'] in ['low','mid','high']
  assert r['instruct']==instruct(r['emotion'],r['flavor_hint'])
  assert all(type(r[k]) is bool for k in [A,'edited','verified'])
  assert type(r['confidence']) in (int,float) and 0<=r['confidence']<=1 and r['acoustic_note'].strip()
  fs=r['flags']
  assert isinstance(fs,list) and len(fs)==len(set(fs))>0 and set(fs)<=set(flags) and ('ok' not in fs or fs==['ok']),u
  assert not r[A] or (3<=r['duration_s']<=6 and r['emotion']=='neutral' and r['flavor_hint']=='default' and fs==['ok'] and r['confidence']>=.85),u
  assert all(r[k]==base[u][k] for k in fields[9:15])
 assert len(set(top))==5 and all(out[u][A] for u in top)
validate(list(out.values()))
path='codex_reviewed_691.'
Path(path+'jsonl').write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in out.values()))
validate(read(path+'jsonl'))
with open(path+'csv','w',encoding='utf-8-sig',newline='') as file:
 w=csv.DictWriter(file,fields)
 w.writeheader()
 for r in out.values():w.writerow({k:"|".join(v) if k=="flags" else json.dumps(v,ensure_ascii=False) if isinstance(v,bool) else v for k,v in r.items()})
assert Path(path+'csv').read_bytes().startswith(b'\xef\xbb\xbf')
with open(path+'csv',encoding='utf-8-sig',newline='') as file:
 for r,x in zip(csv.DictReader(file),out.values(),strict=True):
  r['flags']=r['flags'].split('|')
  for k in ('confidence','duration_s','verified','edited',A):r[k]=json.loads(r[k])
  assert r==x
print('edited',sum(r['edited'] for r in out.values()),'pending',sum(map(len,review.values())),[len(review[i]) for i in range(8)],Counter(r['emotion'] for r in out.values()))
# 在独立副本中加载本轮结果。保留首轮作为 edited 比较基线。
page=Path('../review.html').read_text()
def replace(src,dst):
 global page
 assert src in page,src
 page=page.replace(src,dst)
replace('./review_data.js','../review_data.js')
replace('./merged_691.jsonl','../merged_691.jsonl')
replace('../../Megumin_Dataset_Verified','../../../Megumin_Dataset_Verified')
replace('megumin_phase3_review_state_v1','megumin_codex_round2_review_v1')
replace('惠惠 691 条日语 TTS 情绪人工复核','惠惠 · 第二轮终审')
replace('Qwen3-TTS instruct SFT · 原声直连 wavs_24k','已载入第二轮 · 已修改相对第一轮计算 · 进度独立保存')
replace('AI 初标','二轮结果')
replace('AI 盲听声学备注 (acoustic_note)','二轮听感与首轮对照')
replace('let filterMode = "all";','let filterMode = "unverified";')
input_rows={u:{k:r[k] for k in ('emotion','intensity','flavor_hint','flags','confidence','acoustic_note',A,'instruct','verified','reviewer_note')} for u,r in out.items()}
replace('let baseRecords = [];','const roundTwo = '+json.dumps(input_rows,ensure_ascii=False).replace('<','\\u003c')+';\n  let baseRecords = [];')
replace('const ov = overrides[base.uid];','const ov = Object.assign({},roundTwo[base.uid],overrides[base.uid]);')
replace('emotion: obj.emotion || base.emotion,','''confidence: typeof obj.confidence === "number" ? obj.confidence : roundTwo[obj.uid].confidence,
        acoustic_note: typeof obj.acoustic_note === "string" ? obj.acoustic_note : roundTwo[obj.uid].acoustic_note,
        emotion: obj.emotion || base.emotion,''')
replace('$("dAcousticNote").textContent = r.acoustic_note;', '''$("dAcousticNote").textContent = r.acoustic_note + "　｜　首轮 " + base.emotion + " / " + base.flavor_hint + " / " + base.intensity + (base.neutral_anchor_candidate ? " · 锚点" : "");''')
replace('reviewed_691.jsonl','human_reviewed_691.jsonl')
replace('reviewed_691.csv','human_reviewed_691.csv')
order=[u for i in range(len(groups)) for u in sorted(review[i],key=lambda u:(out[u]['confidence'],u))]
priority=sum(len(review[i]) for i in range(4))
replace('let sortMode = "default";','const auditOrder = new Map('+json.dumps(order)+'.map((uid,i)=>[uid,i]));\n  const firstGroup = r => !r.verified && auditOrder.get(r.uid)<'+str(priority)+';\n  let sortMode = "audit";')
replace('<option value="default">按原表顺序','<option value="audit">按终审报告顺序</option><option value="default">按原表顺序')
replace('if (sortMode === "conf_asc")','if (sortMode === "audit") list.sort((x,y)=>(auditOrder.get(x.uid)??999)-(auditOrder.get(y.uid)??999)); else if (sortMode === "conf_asc")')
replace('["priority_core", "重点必看 (','["audit_first", "终审前四组 (" + baseRecords.map(getMergedRecord).filter(firstGroup).length + ")"],\n      ["priority_core", "重点必看 (')
replace('if (filterMode === "priority" &&','if (filterMode === "audit_first" && !firstGroup(r)) continue;\n      if (filterMode === "priority" &&')
replace('activeUid = baseRecords.length ? baseRecords[0].uid : null;', 'activeUid = null;')
Path('round2_review.html').write_text(page)
# 报告。每个登记的相似对只列一次，另列独立听出的匹配。
pairs={tuple(sorted((u,v))) for u,x in base.items() for v in re.findall(r'(?:OLD|NEW)_\d+',x['near_dup_with'])}
assert len(pairs)==48
new_pairs={(new(j),old(i)) for i,j in extra.items()}
assert not pairs&new_pairs
recs={}
def pair(i,j,s):
 def uid(v):return new(v) if v>0 else old(-v)
 key=tuple(sorted([uid(i),uid(j)]))
 assert key not in recs,key
 recs[key]=s
for i,j in targets.items():
 pair(-i,j,('两条均舍，都是平板幼声，旧版另有提示音' if i==53 else f'留 {new(j)}，舍 {old(i)}。'+out[old(i)]['acoustic_note']+('。净版转写仍需核对' if 'transcript_mismatch' in out[new(j)]['flags'] else '')))
for i in (466,679,683):
 pair(19,i,'分留，019 多禁断の，且在エクス后蓄力断开，需核读音')
 pair(392,i,'分留，392 的喊声后有独立的って，转为说话')
 pair(503,i,'分留，503 先尖叫才急接术名，单喊版没有此前段')
pair(466,679,'分留，466 长音更沙更紧，679 清亮高悬')
pair(466,683,'分留，466 的长音有嘶感，683 起音硬、长音更直')
pair(679,683,'待判，极相近，683 起音稍硬。暂未剔除，若认定同源优先留 679')
pair(-122,-123,'两旧版都舍，122 汝は，123 汝も，分别留 710、135')
pair(135,710,'均留，135 慢沉、汝も，710 较亮较紧、汝は')
pair(135,-122,'不同尾词，135 留，122 换净版 710')
pair(710,-123,'不同尾词，710 留，123 换净版 135')
pair(287,-123,'287 短版另录，起头更有力。123 用 135 替代')
pair(135,287,'均留，287 从我が禁断直接高声起，135 铺垫后压低念出')
pair(259,421,'均留，259 声音较紧，结尾操る者，421 为操りし者')
pair(259,-108,'均留，259 高起直冲，108 末段另有我が力')
pair(421,-108,'均留，421 末字响亮，108 在此处放轻再接一段')
pair(367,-108,'均留，367 略去中段，报号与换气节奏也不同')
pair(343,708,'均留，343 是にして短版，708 另有生業，停连不同')
pair(472,708,'待判，472 多最強の攻撃魔法，末段极近。暂留两条，若确认共享切片首选 472')
pair(107,265,'均留，107 收在ます，265 有前文且结尾多よ')
pair(285,314,'均留，285 起声较缓，314 快速多念ふたたび')
pair(356,483,'均留，356 在来たれり爆发，483 在此压低后继续咏唱')
pair(360,-25,'均留，360 直接高起，025 有较长铺垫，同词段起音更低')
pair(362,-121,'均留，362 开头紧而高，121 同句更缓，长版需核转写')
pair(471,689,'均留，471 连读后接长句，689 在邂逅は后另停一拍')
pair(506,507,'均留，506 单次拖长叫名，507 连唤两次且音高更亮')
assert recs.keys()==pairs|new_pairs, (recs.keys()-pairs-new_pairs,pairs-recs.keys())
m=[]
def line(s=''):m.append(s)
def table(t,rows):
 line()
 line('| '+' | '.join(t)+' |')
 line('|'+'---|'*len(t))
 for row in rows:
  assert len(row)==len(t)
  line('| '+' | '.join(str(v).replace('|','／').replace('\n',' ') for v in row)+' |')
 line()
def link(u):return f'[{u}](../../../Megumin_Dataset_Verified/colab_bundle/wavs_24k/{u}.wav)'
def count(k):return sum(r[k]!=base[u][k] for u,r in out.items())
def label(r):return r['emotion']+' / '+r['flavor_hint']+(' ★' if r[A] else '')
n=sum(not r['verified'] for r in out.values())
edited=sum(r['edited'] for r in out.values())
dist=Counter(r['emotion'] for r in out.values())
first=Counter(r['emotion'] for r in base.values())
matrix=Counter((base[u]['emotion'],r['emotion']) for u,r in out.items())
assert sum(dist.values())==sum(matrix.values())==691
assert set(u for i in review for u in review[i])=={u for u in out if not out[u]['verified']} and n==sum(map(len,review.values()))
assert len(anc)==19 and sum(r[A] for r in base.values())==17
line('# 惠惠日语 TTS 第二轮听审')
line()
line(f'**691 / 691 条已实听，{n} 条待终审，{691-n} 条已确认。** 20 片共 {sum(r["duration_s"] for r in out.values())/60:.2f} 分钟，首遍按每批 4–5 条听取，未跳过，无播放失败。首轮已点名的异常与示例对事先可见，分片只列 UID，独立记录听感后再读取首轮标签及转写。')
line()
line(f'[打开独立终审页](round2_review.html) 默认按报告顺序显示「未确认」，可切换「终审前四组」或对照首轮，修改后导出。下表 UID 可直达本地 WAV。**先听前四组 {sum(len(review[i]) for i in range(4))} 条**，再听反转、主情绪和语气分歧。各条只按最高优先级列一次。')
table(['终审组','条数','原声时长（分）'],[(g,len(review[i]),f'{sum(out[u]["duration_s"] for u in review[i])/60:.2f}') for i,g in enumerate(groups)]+[('合计',n,f'{sum(r["duration_s"] for r in out.values() if not r["verified"])/60:.2f}')])
line('## 改动口径与导入')
line()
line(f'- 与首轮相比，页面计为已修改 **{edited}** 条。主情绪变化 **{count("emotion")}** 条，另有 **{sum(r["emotion"]==base[u]["emotion"] and r["flavor_hint"]!=base[u]["flavor_hint"] for u,r in out.items())}** 条主情绪相同而语气变化。锚点变动 {count(A)} 条，强度变动 {count("intensity")} 条，标记变动 {count("flags")} 条，分类可能重叠。')
line(f'- 主情绪、语气、锚点一致且置信度至少 0.85，未见争议的可确认。{sum(r["edited"] and r["verified"] for r in out.values())} 条只改了强度或普通听感标记，已确认。另有 {sum(not r["edited"] and not r["verified"] for r in out.values())} 条标签未改但有风险或不确定，仍待终审。置信度为主观判断。')
line(f'- 首轮 4 条剔除建议均维持。新增 {dist["drop"]-4} 条，共 {dist["drop"]} 条，其中 22 条是带提示音的旧版，另 6 条为 5 条疑似模仿及 1 条叠声。其余 {691-dist["drop"]} 条仍含待核项，不宜直接全量训练。')
line('- [原页](../review.html) 可导入 [JSONL](codex_reviewed_691.jsonl)，会覆盖同 UID 的本地审核进度。原页只接受可编辑字段，重新导出时 confidence 与 acoustic_note 取首轮。保留二轮原件，或使用独立页，独立页单独存储进度。转写和旧版字段均保留原文，核字意见在 reviewer_note。')
line('- 分片保留独立听感，合并时应用交叉复听结论。重复判断依据听到的声线、停连和气口，不代表文件逐字节相同。未对原声做切分、去噪或修字。')
line()
line('## 推荐参考音频')
line()
line(f'首轮 17 条及新增 2 条对听后保留 {sum(r[A] for r in out.values())} 条候选。★ 代表锚点。首选五条均为 neutral / default、无特殊标记，排序基于清晰度、日常音区、连贯度与停顿。未进行模型合成试听。')
table(['名次','UID','秒','听感'],[(i,link(u),out[u]['duration_s'],note) for i,(u,note) in enumerate(zip(top,['全句连贯，轻重自然，末音短而稳，首选陈述句','中间只短停一次，前后音量均匀，收尾干净','语速适中，建议语气平和，句中换气自然','日常问话后补一句说明，音色稳定，停顿略长','短问和长问之间留白，声线清楚，适合问句对照']),1)])
line('## 双轮情绪变动')
line()
line('行是首轮，列是二轮，末行是最终分布。')
table(['首轮 ↓ 二轮 →']+E+['首轮合计'],[[e]+[matrix[e,f] for f in E]+[first[e]] for e in E]+[['二轮合计']+[dist[e] for e in E]+[691]])
line(f'最大单项迁移为 excited → proud（{matrix["excited","proud"]} 条），集中在高声报号或自信宣告。neutral → angry 有 {matrix["neutral","angry"]} 条，多见拖腔、反问和咬重字音的吐槽。')
line()
line('## 终审清单')
for i,g in enumerate(groups):
 line()
 line(f'### {i+1}. {g}（{len(review[i])}）')
 table(['UID','首轮','二轮','置信度','听感及建议'],[(link(u),label(base[u]),label(out[u]),f'{out[u]["confidence"]:.2f}',out[u]['reviewer_note']) for u in sorted(review[i],key=lambda u:(out[u]['confidence'],u))])
line('## 重复对听附表')
line()
line('此处仅作对听依据，不增加终审条数。保留指音频取舍，仍以终审清单的转写和情绪核对为准。新增对保持原 near_dup_with 不变，方便原页往返。')
for name,ps in [('首轮 48 对',pairs),('另发现 5 对',new_pairs)]:
 line('### '+name)
 table(['A','B','取舍与依据'],[(link(i),link(j),recs[i,j]) for i,j in sorted(ps)])
line('## 校验方式')
line()
line('在 codex_review 目录运行 `python3 -B merge.py` 重建并检查分片、UID、枚举、模板、布尔值、锚点、原始字段和 UTF-8 BOM CSV 往返。运行 `node check_import.cjs` 调用原页导入导出函数，并用模拟 DOM 检查独立页的预载、筛选、修改、导入导出和 WAV 路径。未操作浏览器中的真实进度或本地服务。')
Path('codex_audit_report.md').write_text('\n'.join(m)+'\n')
