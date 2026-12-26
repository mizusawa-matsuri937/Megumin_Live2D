from pathlib import Path
import json,html,hashlib,re
D=Path(__file__).resolve().parents[1];E=D.parent
def read(f):return json.loads((D/f).read_text())
model=read('records/model.json')
qa=read('qa/results.json');a=qa['frames'];source=read('../qa/tripo.json')['test']['T09'];w=read('qa/old_wrist.json')
assert qa['model']==model['sha256'] and qa['source']['ok'] and qa['restored']
assert all(d['head_neck']['single_loop']for d in a.values())
m=a['5'];installed=read('team/review/installed.json')
j=read('team/review/baseline.json')
rows=read('records/control.json')
t=[['帧','来源','头部比例','头颈环段数','全身体表自交','短袖 / 短裤','发头 / 短袖','鞋底最低 Z']]
def value(v):return '—' if v is None else str(v)
for i,d in enumerate(rows,1):
 q=a[str(i)];g=q.get('shirt',q.get('shirt_upper'))
 t.append([str(i),d['key'] or 'N01',f"{100*d['scale']:.1f}%",str(q['head_neck']['pairs']),value(q.get('SI')),f"{g['contacts']} / {value(q.get('shorts',{}).get('contacts'))}",str(q['head_shirt']['contacts']),f"{min(q['sole'].values()):.2g}"])
wa=lambda q,side:100*min(x['area']for x in q[side])
ca=sum(1 for q in a.values() if 'SI'in q)
pitch=read('../tripo/all_motion.json')['walk'][6];old=pitch['Head'][0]-.5*(pitch['LeftArm'][0]+pitch['RightArm'][0])
scale=0.918
text=f"""# 惠惠 · 头颈、腕部与步态 R2

[同机位对照](index.html#W07)　[下颌近景](index.html#J01)　[左腕](index.html#H01)　[完整 Blender 试件](model/{model['file']})　[回读数据](qa/results.json)

## 先看第 5 帧

打开工程停在第 5 帧。它和旧 T09 都来自 Tripo 的 walk 第 7 帧。第 2 帧是放松站姿，3 至 9 是不同步相，1 和 12 是恢复原始身体的中性姿态。10 和 11 保持第 5 帧的动作，供比较头部尺寸。默认用鞋袜层，右上角也能选赤足层。根高按每帧鞋底求解，赤足层共用这个原点。通过视口右上角叠加选项检查骨架。姿态采用离散关键帧。

- 复用 Tripo 原人形动作，把关节方向重定向到 E03 已有的 95 骨分段变形架。保留过去的工程数据，舍弃旧 P 系列的姿态。R2 仅保留本次检查用的 12 帧。Tripo 原始 65 骨 FBX、旧高模工程及 N01 均保留，新增 Tripo 消耗为 0。
- 头部尺寸按原比例的 91.8% 试做，未改五官相对位置和原始网格。以原头高 0.205 BU 等比换算，在站姿第 2 帧约 {a['2']['hair_top']/(.205*scale):.2f} 头身。此比例供外观审看。第 10 帧为 100%，第 11 帧为 95.5%。原头部模型仍独立可拆。
- 以各自骨架头部旋心到双上臂旋心中点的前向距离比较，原 T09 约 {old:.5f} BU，第 5 帧 {m['head_offset']:.5f} BU。两套骨架的旋心定义有小幅差异，需结合侧面看。胸廓、两段颈骨、头部共同调整，前脚跟着地和后脚跟抬起由下肢姿态完成。没有拉长小腿。
- 左手采用连续前臂扭转，腕部留出少量屈伸，手指按小指、无名指、中指、食指逐渐放松。取腕心前后 0.006 BU 内 5 个顶点带的两个最大协方差特征值计算椭圆面积代理，左侧最小值从原始形体的 {wa(w,'L'):.1f}% 恢复到 {wa(m['wrist'],'L'):.1f}%，右侧从 {wa(w,'R'):.1f}% 到 {wa(m['wrist'],'R'):.1f}%。这是同批顶点的局部粗细指标，并非闭合体体积。[旧腕部数据](qa/old_wrist.json)
- 关闭服装遮挡检查第 5 帧的全身 {read('qa/full-5.json')['faces']:,} 个三角面。自交从原 T09 的 {source['mesh']['all_intersections']:,} 对降至 {m['SI']} 对。两只鞋底最低点分别为 {m['sole']['shoeL3']:.3g} 和 {m['sole']['shoeR3']:.3g} BU。手套和试杆未启用。

## 从下颌到领口的过渡

下颌底部按 D02 下表面实测高度展开上颈，前斜侧用更长的曲面承接。中段两侧收窄，向衣领处逐渐放宽，保留 N01 的后颈走向。局部曲面写入 R2 身体形态键。下颌暖影按头颈真实交线及下巴外轮廓衰减，未改写原始自定义法线。1 和 12 帧的修形与材质介入均归零。

修订形体在绑定前的正前方 ±60° 范围，交线两侧的几何法线偏折均值从 {j['sectors']['visible_front']['mean']:.2f}° 降至 {installed['sectors']['visible_front']['mean']:.2f}°。第 5 帧重开后，头颈仍是 {m['head_neck']['pairs']} 段单一闭环，头发及头部对上衣净距 {m['head_shirt']['distance_BU']:.6f} BU。交界保持可拆内接，未焊接拓扑。背面隐藏区仍有较大交角，内部回折区少数面的面积比可达 4.18。上颈侧缘放大可见极细的掠射明暗线，不能把正前区结论外推到整圈。

## 复核范围

表中为接触或自交对数。{ca} 帧做了完整身体自交和短袖、短裤对身体的穿插检查，其余帧只检查上身局部与上衣，短裤和整身自交留空。每个姿态均复验头颈闭环和头发、头部对上衣。第 5、9 帧另逐件核对 16 件鞋袜与身体。鞋底以 Z=0 为基准。接触对数不代表接触面积。连续行走、速度和滑步未验证。R2 不包含高举、握杆及其他旧试验，不能视为 E03 全阶段定稿。

"""
table='| '+' | '.join(t[0])+' |\n|'+'---|'*len(t[0])+'\n'+'\n'.join('| '+' | '.join(row)+' |'for row in t[1:])
end=f"""
## 独立分工与原始证据

- jaw_join 负责颌下承托曲面，按实测轮廓比较 A 至 J。[I 版截面](team/jaw/section.svg)
- neck_shape 负责颈部中段与肩颈轮廓，选用 fair。[颈部测量](team/neck/fair.json)
- join_normals 负责原始法线和暖影接续。[区域与参数](team/normals/blend.json)
- neck_review 独立复核交角和真实渲染。G 版正前几何均值略小，I 版在 45° 和 60° 的两向可见折角更均衡。[复核说明](team/review/README.md)
- 主工程整合了骨架重定向、腕指、双脚接地、鬓发避碰、形态键、实渲与保存后复查。第 1 和 12 帧头部、身体求值坐标各自逐字节一致。原坐标、面序、UV 和已有手型的回读摘要通过。R2 主工程 SHA-256 为 `{model['sha256']}`。

[照片机位及来源](records/frames.jsonl)　[交界改点记录](records/join.npz)　[文件清单](records/SHA256SUMS)
"""
(D/'README.md').write_text(text+table+'\n'+end)
def content(s):
 s=re.sub(r'\[([^\]]+)\]\(([^)]+)\)',r'<a href="\2">\1</a>',html.escape(s)).replace(chr(96),'')
 return ''.join('<h2>'+l[3:]+'</h2>' if l.startswith('## ')else '<h1>'+l[2:]+'</h1>'if l.startswith('# ')else '<p>'+l.removeprefix('- ')+'</p>' for l in s.splitlines()if l)
top=(E/'report.html').read_text().split('</style>')[0].replace('惠惠 · Tripo 回读与验收','惠惠 · R2 修订报告')+'</style>'
(D/'report.html').write_text(top+content(text)+'<article><table>'+''.join('<tr>'+''.join('<td>'+v+'</td>'for v in row)+'</tr>'for row in t)+'</table></article>'+content(end)+'</html>')
