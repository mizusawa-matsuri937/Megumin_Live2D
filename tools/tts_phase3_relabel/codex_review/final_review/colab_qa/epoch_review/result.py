from compare import *
import csv
folder=Path('../../colab_outputs/eval_audition_all_epochs')
key=list(csv.DictReader((folder/'answer_key.csv').open(encoding='utf-8-sig')))
val={r['epoch']:r['val_loss']for r in json.loads((folder/'metrics.json').read_text())}
sig={(r['test'],r['voice']):r for r in json.loads(Path('signals.json').read_text())}
locked=json.loads(Path('blind_ranking.json').read_text())
order=[r['voice']for r in locked]
assert order==sorted(voices,key=lambda v:-summary(v)[7])
epoch={}
assert len(key)==len(by)==len(sig)==len({r['file']for r in key})==108
for r in key:
 t,v,e=(int(r[k])for k in ('test','voice','epoch'))
 assert epoch.setdefault(v,e)==e and all(r[k]==jobs[str(t)][k]for k in ('text','style','instruct'))
 assert r['file']==f'wav/test{t:02}_voice{v:02}.wav' and abs(float(r['seconds'])-sig[t,v]['duration'])<=.0001
assert set(epoch.values())==set(range(6))
def ref(t,v,desc):
 return f'[{desc}](../../colab_outputs/eval_audition_all_epochs/wav/test{t:02}_voice{v:02}.wav)'
lines=['# 日语情绪 SFT 六轮盲听','',
'**首选 voice03，EXPORT_EPOCH = 2。** 角色句的咏唱、害羞、虚脱分别排第 1、2、2。若重点是中性日常聊天、空指令和低落表达，备选 voice04 对应第 4 号检查点。','',
'18 组共 108 条，每组由一个独立听审代理按随机次序比较六版。组内可见台词和语气要求，评分冻结后才查看轮次及验证损失。综合分按音色自然稳定 35%、情绪贴合 35%、日语清晰完整 30% 计算，各题等权。每题排序由听审者另行给出。每段仅一次生成、单人次模型评审，接近的分数只作参考。','',
'|版本|epoch|音色|情绪|咬字|同句 14 组|角色 4 组|综合 / 5|前二次数|验证损失|','|---|---|---|---|---|---|---|---|---|---|']
for v in order:
 a=summary(v)
 lines.append(f'|voice{v:02}|{epoch[v]}|{a[4]:.2f}|{a[5]:.2f}|{a[6]:.2f}|{summary(v,alltests[:14])[7]:.2f}|{summary(v,alltests[14:])[7]:.2f}|{a[7]:.3f}|{a[2]}|{val[epoch[v]]:.4f}|')
lines+=['','训练损失逐轮下降，验证损失从 2.5062 升至 3.0842，提示过拟合风险。按最低验证损失会自动导出 epoch 0。108 条未发现相同 PCM 或到达满刻度的样本。','',
'## 各题首选和两个候选的听感','','点击名次播放原文件。','','|题目|该题首选|voice03 · epoch 2|voice04 · epoch 4|','|---|---|---|---|']
for t in alltests:
 best=next(v for v in voices if by[t,v]['rank']==1)
 def desc(v):return ref(t,v,'第'+str(by[t,v]['rank'])+'名')+' '+by[t,v]['reason']
 lines.append(f"|{t:02} {jobs[str(t)]['style']}|{ref(t,best,'voice%02d'%best)}|{desc(3)}|{desc(4)}|")
Path('六轮盲听对比.md').write_text('\n'.join(lines)+'\n')
with open('逐条听评.csv','w',encoding='utf-8-sig',newline='') as f:
 w=csv.writer(f);w.writerow('文件 epoch 目标 日文 音色 情绪 咬字 综合 组内排名 异常等级 依据 秒 有声帧RMS_dBFS'.split())
 for r in key:
  t,v=int(r['test']),int(r['voice']);x=by[t,v]
  w.writerow([r['file'],r['epoch'],r['style'],r['text'],x['tone'],x['emotion'],x['clarity'],round(grade(x),3),x['rank'],x['risk'],x['reason'],r['seconds'],sig[t,v]['active_db']])
print('mapping, prompt, duration and filename verified',len(key),'winner',epoch[order[0]])
