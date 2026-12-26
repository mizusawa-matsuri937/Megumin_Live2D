"""Validate only this agent's own plates and export gallery-ready entries."""
import json
from pathlib import Path
import hashlib
from PIL import Image
from xml.etree import ElementTree
HERE=Path(__file__).resolve().parent
entries=[
 ('proportions','N01 静止比例与定位','比例基准','由 N01 定位点和原截面台账正交投影。分开看肩宽和肩关节中心距，也可核对 E01 K 的双侧骨长。'),
 ('rig','全身 FK 与骨骼层级','骨架投影','读取 02 组骨表的头尾和父级。中轴、辅助、鬓发、手足接触点分别标色，左右侧使用各自的实际位置。'),
 ('axes','髋、膝、踝与趾部旋向','局部轴','按骨表的局部功能轴独立旋转，检查髋前屈、膝后屈及足部上弯方向。下方为 F01 R2 支点与趾骨的投影。'),
 ('proxies','18 个粗碰撞代理','碰撞代理','由 N01 代理截面与局部轴重建网格，并核对 02 组随动映射。粗代理用于筛查接近区域，接触仍以真实表面为准。'),
 ('design','6,544 四边面设计笼','拓扑线框','N01 原数据块的线框投影，仅供拓扑对照。前臂为封口，颈部上界与 N01 完整身体相差约 0.049061 BU。'),
 ('shoulder','左肩权重和腋下修正','蒙皮权重','以 04 组局部权重函数在 N01 原顶点逐点计算。前三幅用相同色标，右下为修正增减量。整身绑定还包含颈部与前臂分配。'),
]
if (HERE/'sections.png').exists():
    entries.append(('sections','侧抬 90° 的肩袖截面','关节截面','04 组 Blender 局部试件的真实求值网格。统一切面与图尺，追踪袖山凹陷、腋下交叉和局部修正。'))
result=[];manifest={}
for stem,title,mode,note in entries:
    path=HERE/(stem+'.png')
    with Image.open(path) as img:
        assert img.size==(2120,1490);img.verify()
    for ext in ('.png','.svg'):
        f=path.with_suffix(ext)
        if not f.exists():continue
        if ext=='.svg': ElementTree.parse(f)
        manifest[f.name]=hashlib.sha256(f.read_bytes()).hexdigest()
    result.append(dict(id='T01_'+stem,title=title,group='tech',note=note,
        frames=[dict(src='team/01/'+path.name,mode=mode)]))
(HERE/'gallery.json').write_text(json.dumps(result,indent=1,ensure_ascii=False)+'\n')
(HERE/'plates_sha256.json').write_text(json.dumps(manifest,indent=1)+'\n')
print(len(result),'plates,',len(manifest),'image files checked')
