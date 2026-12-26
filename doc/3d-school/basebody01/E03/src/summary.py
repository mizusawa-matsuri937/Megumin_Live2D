from pathlib import Path
import json,html,hashlib
P=Path(__file__).resolve().parents[1]
read=lambda f:json.loads((P/f).read_text())
q=read('qa/tripo.json');low=read('qa/native.json');m=read('records/tripo-model.json');ta=read('tripo/tasks.json');samples=read('tripo/samples.json')
poses=q['test'];images=(P/'records/frames.jsonl').read_text().splitlines()
actual=[v for v in ta.values() if isinstance(v,dict) and v.get('task_id')]
assert len(actual)==12 and all(v['status']=='success' for v in actual)
credits=sum(v.get('reference_cost',0)for v in actual)
weights=q['weights']
full=[r for r in poses.values() if 'mesh' in r]
rows=[]
for d in samples:
 tag=d['id'];a=poses[tag];k=a['contact'];r=low['result'][tag]
 rows.append([tag,d['title'],d['take']+' / '+str(d['sample']),str(r['nonadjacent']),str(a['mesh']['all_intersections']) if 'mesh'in a else '—',str(k['shirt']['contacts']),str(k['shorts']['contacts']),f"{a['min_bare']-.018:+.6f}",f"{a['min_shoe']:+.6f}"])
title=['试件','观察内容','Tripo 片段 / 帧','P2 接触','高模自交','上衣接触','短裤接触','赤足 ΔZ','鞋底 ΔZ']
desc=f"""# 惠惠 · E03 / Tripo 运动试件

**未通过变形验收。** 本轮按用户最新指示切换到 Tripo。以 T00–T19 标识直接取自 Tripo 的诊断状态。首轮 P00–P19 已被否决，后续文件中的 T 编号不能按旧 P 编号解读。CURRENT.json 保持 E02 N01。

## 打开与操作

- [离线验收页](index.html#T09) 提供 {len(images)} 张由 Tripo 版高模回读的 Cycles 实渲、20 张原网格工程图和部分低成本传递方式对照。M 白模、J 骨架、S 滑动、P 并排、A 轮看、F 全屏。菜单只显示已有证据。
- [Tripo 原网格和 5 段动作](tripo/Tripo_P2_five_actions.blend) 保留原始云端骨架和 52 组权重。第 1–20 帧切换取样。播放原片段时选择 Tripo 骨架，打开 Dope Sheet 的 Action Editor，选择相应的 Armature 动作并将结束帧调整到该片段终点。对照动作根位移时优先使用未经处理的 [完整 FBX](tripo/E03_P2_tests.fbx)。
- [N01 高模传递试件](model/{m['file']}) 直接在时间轴输入 1 到 20。1 与 20 是中性。2 放松站立，6 上举途中，7 双臂高举，10 迈步，15 施法前伸，19 坐姿挥手。01 赤足、02 鞋袜图层共用原身体。在 00 集合选中 Tripo 骨架，打开视口叠加即可查看，在姿态模式选择骨骼。72 存放原 Tripo 控制网格。查看它时隐藏角色显示层。70 为原静态定位和代理，未接回新骨架。71 保留衣片控制源。G02 与左袖口已传递权重且默认隐藏，验证杆保持原静态位置。
- 身体 E02 的几何节点默认衣物位 3，沿用上衣、短裤的可逆覆盖。关闭其显示与渲染开关即可检查完整身体。回读检查关闭了遮挡。未删原始面。导出的 FBX 本身是中性无贴图网格。高模保留原材质和灯光，上衣拼色按静态坐标固定。
- [首轮工作记录及 12 个分工](records/first-review.md) 记录已否决的测试与范围。旧的 Megumin_BaseBody_E03.blend 仅作首轮存档，请勿当作本次 Tripo 试件。

## 来源和消耗

N01 工程 SHA-256 为 `{m['source']}`。生成传输件时在内存内对头和身体作文件减量，带上原运动服，未上传贴图、骨架、脚本或 Blender 工程。Tripo 接收 {read('tripo/source.json')['bytes']:,} 字节几何 GLB。P2.0 请求上限 25,000，实际返回 11,316 点、10,100 个四边面、2,135 个三角面、1 个五边面。Mixamo 身体骨架 65 根，含五指，52 个有效顶点组。这是一份独立的单层外表面参考。原始网格的加权点、UV 和局部手型在 N01 内保留。

Tripo 智能四边面 P2.0 参考 40 积分，双足绑定参考 20，5 个官方预设重定向各参考 10，合计参考 {credits}。12 个云端操作均成功，含 1 次导入和 4 次导出。实际账单未取得。未发起重新设计、纹理生成或公开发布。

[任务回执](tripo/tasks.json) · [四边面 FBX](tripo/E03_P2.fbx) · [带骨架 FBX](tripo/E03_P2_rig.fbx) · [动作与采样记录](tripo/samples.json)

## 几何验收

重开 Blender {m['blender']} 检查。身体静态坐标、原三角顺序、面角、两套 UV、原形态键和受保护属性摘要与 N01 一致。{len(weights)} 件显示对象均有一个 Tripo 骨架修改器，无权重点 {sum(a['empty']for a in weights.values())}，权重和最大误差 {max(a['max_error']for a in weights.values()):.3g}。20 个采样相对 Tripo 源动作的骨矩阵最大分量误差 {max(a['matrix_error']for a in poses.values()):.3g}，骨长最大偏差 {max(a['length_error']for a in poses.values()):.3g} BU。T19 与 T00 的原生网格及高模可见件坐标分别逐字节一致。T00 未遮挡身体对 N01 坐标的求值误差最大 {poses['T00']['rest']['max']:.3g}，平均 {poses['T00']['rest']['mean']:.3g}，P99 为 {poses['T00']['rest']['p99']:.3g} BU。

原生 P2 数据列为排除共点的不同三角面接触数，包括部件接触。高模自交按实际 7,773,146 个三角面执行 BVH 与共点、共边额外穿插检查。两列网格、算法和面数不同，不能直接比较。上衣与短裤列为对身体接触对数。有高模自交值的 {len(full)} 个样本采用完整身体，其他 14 个样本只测主体和四肢近端，不含远端手腕与手指。横线表示未进行整身自交检查。ΔZ 单位 BU，相对 0.018 和 0 计算，负数为低于基准。鞋底只计两只 Last 网格。Tripo 的根平移已重新居中并按控制网格最低点设置观察基准，不能据此验证步态止滑或地面反力。

"""
table='| '+' | '.join(title)+' |\n|'+'---|'*len(title)+'\n'+'\n'.join('| '+' | '.join(row)+' |'for row in rows)
end=f"""
## 结论与边界

肩袖在放松站立和迈步样本中的过渡比首轮高举时的团块更自然。高举时袖山到腋窝仍发生拉伸，T06 角色左侧腋下有可见的皮肤穿出。手腕和指节在动作中仍有局部折叠，手部的密集原网格会放大粗网格权重变化。原生 P2 也有非相邻面接触。T00 全量自交为零，5 个非中性全量样本都有自交。目视外观与底层几何结果分开记录。

收到改用 Tripo 的指示后停止了原有手工试修。P2.0 的骨架、原权重和动作均来自 Tripo。Blender 中按源面插值传递，近躯干和运动服共用按距离与三角面面积归一的 P2 权重，保留原指部最近面插值。高模投影不等同于原始云端文件。没有重做原有手指、眉眼、后颈或足部造型。高模保持角度取样，未将原预设的根轨迹作为连续动作交付。

当前可用于定位问题与检查 Tripo 源资产。尚未完成原 P00–P19 全矩阵、双手握杆、G02 动态接触、头发避碰、全部姿态的截面与重心复验。旧版检测结果不能替代当前检测。进入 E04 前仍须消除体表自交、衣物穿插和支撑偏差，并由用户检查完整姿态。后续沿用混合式赛璐璐方向。本次没有进行风格重制。

[高模回读](qa/tripo.json) · [Tripo 原网格复验](qa/native.json) · [Cycles 台账](records/frames.jsonl) · [高模 SHA-256](records/tripo-model.json) · [文件摘要](records/SHA256SUMS)
"""
(P/'README.md').write_text(desc+table+'\n'+end)
import re
def fmt(s):
 s=re.sub(r'\[([^\]]+)\]\(([^)]+)\)',r'<a href="\2">\1</a>',html.escape(s))
 s=re.sub(r'\*\*([^*]+)\*\*',r'<b>\1</b>',s)
 s=s.replace(chr(96),'')
 return ''.join('<h2>'+l[3:]+'</h2>'if l.startswith('## ') else '<h1>'+l[2:]+'</h1>'if l.startswith('# ')else '<p>'+l.removeprefix('- ')+'</p>' for l in s.splitlines()if l)
web='''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>惠惠 · Tripo 回读与验收</title><style>body{background:#f4f6f8;color:#243345;font:16px/1.85 system-ui;margin:auto;max-width:1160px;padding:4% 6%;overflow-wrap:anywhere}h1{font-size:31px}h2{margin-top:2em;color:#08736d}b{color:#ae344b}a{color:#136a73}article{overflow:auto}table{font-size:14px;background:white;color:#344657;border-collapse:collapse;white-space:nowrap;width:100%;font-variant-numeric:tabular-nums}th,td{padding:6px 10px;border-bottom:1px solid #e0e6ea}td:first-child a{font-weight:bold}tr:hover{background:#e0eef3}th{text-align:left;background:#233346;color:white}</style>'''
web+=fmt(desc)+'<article><table><tr>'+''.join('<th>'+x+'</th>'for x in title)+'</tr>'
for row in rows:web+='<tr><td><a href="index.html#'+row[0]+'">'+row[0]+'</a></td>'+''.join('<td>'+x+'</td>'for x in row[1:])+'</tr>'
(P/'report.html').write_text(web+'</table></article>'+fmt(end)+'</html>')
