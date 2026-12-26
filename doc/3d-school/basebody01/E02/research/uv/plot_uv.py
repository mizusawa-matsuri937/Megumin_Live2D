"""由身体 UV 向量和记录生成离线坐标图，采用与求解器一致的 NumPy + SciPy 环境。"""
from pathlib import Path
import sys,json
import numpy as np

OUT=Path(__file__).resolve().parent
ROOT=OUT.parents[1]
sys.path.insert(0,str(ROOT/'src'))
from body_uv import islands,boundary


def graph():
    stats=json.loads((OUT/'metrics.json').read_text())
    hits=json.loads((OUT/'overlap.json').read_text())
    z=np.load(ROOT/'work'/'cage.npz')
    uv=np.load(OUT/'body.npz')['uv']
    board=1024
    parts=['''<svg width="1520" height="1180" viewBox="0 0 1520 1180" 
      xmlns="http://www.w3.org/2000/svg" role="img" aria-labelledby="title">
      <title id="title">E02 身体 UV 各岛边界与全量检查</title>
      <style>text{font-family:"PingFang SC","Noto Sans CJK SC","Microsoft YaHei",sans-serif;fill:#21334a}
      .h{font-size:29px;font-weight:650}.m{font-size:20px;font-weight:600}
      .s{font-size:17px;fill:#57697a}.i{font-size:13px;font-weight:500;fill:#25354a}</style>
      <rect width="1520" height="1180" fill="#f4f7fa"/>
      <text x="50" y="54" class="h">E02    标准身体  /  UV 独立展开</text>
      <text x="1074" y="53" text-anchor="end" class="s">+U 向右 · +V 向上  /  0–1</text>
      <g transform="translate(50 96)">
      <rect width="1024" height="1024" fill="#fff" stroke="#b5c1cb"/>''']
    for i in range(64,1024,64):
        parts.append(f'<path d="M0,{i}h1024 M{i},0v1024" stroke="#e5eaf0" stroke-width=".75"/>')
    palette=[
        ("#8bb7ed","#3c6ea6","躯干与颈段",2),("#e9b168","#a36521","上臂与前臂",2),
        ("#70c5b1","#277964","大腿至踝上方",2),("#bba4e1","#745492","脚背、足底与脚趾",14),
        ("#becbd5","#687789","颈端与腕端封口",3)]
    names={"Arm":"手臂","Leg":"腿","Dorsal":"脚背","Sole":"足底"}
    for name,idx,p,t in islands(z['v'],z['f'],z['parent'],z['base_q']):
        outer=boundary(len(p),t)
        pos=np.empty((len(p),2))
        pos[t]=uv[idx]
        pos[:,1]=1-pos[:,1]
        pos*=board
        pts=' '.join(f'{x:.3f},{y:.3f}' for x,y in pos[outer])
        cat=(4 if 'cap' in name else 1 if 'Arm' in name else 2 if 'Leg' in name
             else 0 if '_' not in name else 3)
        fill,stroke,_,_=palette[cat]
        parts.append(f'<polygon points="{pts}" fill="{fill}" fill-opacity=".83" stroke="{stroke}" stroke-width="1.2"><title>{name}</title></polygon>')
        if name=='Trunk':
            label='躯干'
        elif name.split('_')[-1] in names:
            label=('左' if name[0]=='L' else '右')+names[name.split('_')[-1]]
        else:continue
        x,y=pos.mean(axis=0)
        cls="m" if cat<3 else "i"
        parts.append(f'<text x="{x:.2f}" y="{y+5:.2f}" text-anchor="middle" class="{cls}">{label}</text>')
    parts.append('</g><g transform="translate(1118 96)">')
    totals=stats['totals']
    def line(y,value,cls="s"):
        parts.append(f'<text x="0" y="{y}" class="{cls}">{value}</text>')
    line(30,f"{stats['chart_count']} 个岛  /  覆盖率 {totals['atlas_fraction']:.2%}","h")
    line(72,"按二级细分的静态身体统计")
    for i,(fill,stroke,label,n) in enumerate(palette):
        y=135+46*i
        parts.append(f'<rect x="0" y="{y-17}" width="22" height="20" rx="4" fill="{fill}" stroke="{stroke}"/>')
        parts.append(f'<text x="38" y="{y}" class="s">{label} · {n} 岛</text>')
    line(400,"三角形全量检查","m")
    line(443,f"{hits['triangles']:,} 个三角形，倒置或退化 {hits['negative_or_flat']} 个")
    line(481,f"{hits['strict_bbox_candidates']:,} 对候选，正面积重叠 {hits['positive_area_overlap_pairs']} 对")
    line(519,f"{stats['island_pairs_checked']} 对岛，相交或嵌套 {stats['island_contacts_or_nesting']} 对")
    line(609,"间距与畸变","m")
    line(652,f"最小岛间距 {stats['minimum_island_gap']:.6f} UV")
    line(690,f"最小外边距 {stats['atlas_edge_gap']:.6f} UV")
    line(728,f"轴向伸长比 P99 为 {totals['anisotropy']['p99']:.3f}")
    line(766,f"轴向伸长比最大值为 {totals['anisotropy']['max']:.3f}")
    line(867,"使用范围","m")
    line(912,"不含独立双手、上颈与接续带。")
    line(950,"原封口只供拼接前核查。")
    line(988,"与其他区合图后须复核间距。")
    parts.append('</g></svg>')
    (OUT/'atlas.svg').write_text('\n'.join(parts)+'\n')


if __name__=='__main__':
    graph()
