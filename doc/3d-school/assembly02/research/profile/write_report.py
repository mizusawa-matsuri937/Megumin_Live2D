"""Create the profile and matching-camera measurement notes from the checked inputs."""
import json,hashlib
from pathlib import Path
Q=Path(__file__).resolve().parent
get=lambda n: json.loads((Q/n).read_text())
r=get('measure_A02.json')
v=get('balance.json')
b=get('registration.json')['alignments'][0]
def row(k):
 d=r[k];t=d['at40_60'];ang=t['tilt_vs_Z_deg'];dx=t['dx'][2];depth=d['sections'][24][6]
 return f"| {k} | {ang[2]:.2f}° | {ang[0]:.2f}° | {ang[1]:.2f}° | {dx:.5f} | {depth:.5f} |"
old,new=r['A01'],r['A02']
oldt,newt=old['at40_60'],new['at40_60']
a,b2=v['A01'],v['A02']
m=get('views.json')
u=get('angle.json')
assert m['neck_patch_sha256']==new['patch_sha256']
for tag in ['A01','A02']:
 for k in ['jawL','rearL']:
  src=m[tag][k]
  assert hashlib.sha256((Q/src['path']).read_bytes()).hexdigest()==src['sha256']
s=f"""# A02 · 侧颈独立复测

[侧面实渲与颈轴对照图](axis.png)　·　[前后轮廓与质心](measure_A02.json)　·　[头肩相对位置](balance.json)　·　[画幅和来源记录](views.json)

## 反馈机位

对用户截图与 A01 左侧 60° 至左后 136° 范围的 15 张实际渲染进行取样配准。仅移动和等比例缩放取样窗口。与反馈最相符的是 [A01 左后 105°](../../../assembly01/review/color/l105.png)，该帧对应的原图中心为 ({b['center_to_a01_px'][0]:.2f}, {b['center_to_a01_px'][1]:.2f}) px，截图每像素对应源图 {b['source_px_per_screenshot_px']:.6f} px。每隔两像素对比灰度，平均绝对误差约 {b['sampled_mean_abs_luma_error']:.2f} / 255。其余机位经过初筛即可排除。详见[配准参数](registration.json)。原截图仅用于确认观察角度。

[回投复核](angle.json)显示，截图覆盖约 {u['screenshot_w_h_BU'][0]:.5f} × {u['screenshot_w_h_BU'][1]:.5f} BU。A01 补拍与 A02 正式左后近景各取 {u['closeup_squared_width_BU']:.3f} BU 方形画幅，能覆盖反馈区域。两中心映射到截图后的差异在 0.2 像素以内。另沿该机位的水平轴，将两版颈网格的每层前后极值投影到左后 105°，抛开发束、衣领遮挡后，Z=0.940–0.960 的轮廓中线夹角从 {u['A01']['nape_throat_mid_angle_from_vertical'][2]:.2f}° 降至 {u['A02']['nape_throat_mid_angle_from_vertical'][2]:.2f}°。下表保留纯左侧 90° 的标准值。

- 左侧 90°，比较 [A01](../../../assembly01/review/color/jawL.png) 与 [A02](../../review/color/jawL.png) 的下巴、耳位和肩峰。两版采用相同的相机和画幅。
- 左后 105°，比较 [A01 独立补拍](../baseline/rearL.png) 与 [A02](../../review/color/rearL.png)。这一列从两个完整三维工程的同机位实渲中截取同一区域。保持角色与画面方向一致，向画面左方为前。
- 两版同一位置的中线和竖直线画在右侧独立的网格图里。实渲照片区域没有在接缝上画线，也未修改像素来修饰轮廓。

## 上颈倾角、厚度与头位

原身体与两次装配均使用 C26B 世界坐标。+X 为前，+Y 为角色左，+Z 为上。对原材质 22 的颈部皮肤逐面求与水平面的交线，从 Z=0.938 到 0.964 每 0.0005 BU 取一层，合计 53 层。各层轮廓取前后边界 X 最大值与最小值，二者的中点为这里的颈轴。用相同的 Z=0.940 与 Z=0.960 两个截面，计算连接两中点的直线相对于竖直的前倾角。该方法包含头发和衣领挡住的颈面，忽略相机外观造成的遮挡。长度单位为 BU。

| 版本 | 颈轴前倾 | 后缘前倾 | 前缘前倾 | 颈轴向前偏移 | Z=0.950 前后厚度 |
|---|---:|---:|---:|---:|---:|
{row('C26B')}
{row('A01')}
{row('A02')}

- A01 将上颈推向前方，Z=0.950 处的前后厚度较 C26B 减少约 {(1-old['sections'][24][6]/r['C26B']['sections'][24][6])*100:.1f}%。原斜颈和变薄均能从实际三角网格复现。
- A02 上述同段的颈轴向前偏移量减少 {(1-newt['dx'][2]/oldt['dx'][2])*100:.1f}%。改用截面有向面积质心再测一遍，前倾角由 {oldt['tilt_vs_Z_deg'][3]:.2f}° 降至 {newt['tilt_vs_Z_deg'][3]:.2f}°。只截取 Z=0.940–0.956 的较短一段，颈轴角由 {old['at40_56']['tilt_vs_Z_deg'][2]:.2f}° 降至 {new['at40_56']['tilt_vs_Z_deg'][2]:.2f}°。
- 按 D02 的标准头高 H，在发顶下方 0.1、0.2……0.8 H 的八个位置，分别取 Z 上下 0.001 BU 内顶点的前后极值中点，再取八个中点的中位数，作为**侧影中心**。C26B 两侧着衣肩峰在 |Y|=0.078±0.0005 的顶点带取最高点，二者 X 均值约 {v['shoulder_midpoint'][0]:.5f}。由此得到的头部侧影中心相对肩峰前移从 {a['shoulder_dx']:.5f} 降至 {b2['shoulder_dx']:.5f} BU。头部侧影中心相对 Z=0.938 颈根中线由 {a['root_dx']:+.5f} 变为 {b2['root_dx']:+.5f} BU。该指标反映画面上的平衡关系，未计算物理质量重心。
- 下颏最低点的 X 从 {a['chin_xyz'][0]:.5f} 回到 {b2['chin_xyz'][0]:.5f}。颈线与头部位置均在左右正侧、后斜及中性 A-Pose 检查。以上数据只用于静态造型比较。

## 实渲复核

复看 A02 正式左、右 90° 的半身、下颌与颈部，以及左、右 105° 的后颈近景。整头回到领口上方，后领至发根之间不再出现 A01 的长斜坡。两边耳后仍有一小段较深的发下阴影，在 105° 特写里较容易看见。颈缘同后发之间有自然分开的发束，侧面未见第一轮试片那样的耳下大块透底。肩前头发沿衬衫和披肩弯曲，正侧面可检查颈线是否前探，105° 更适合观察靠近领座的弧度。

## 鬓发落点的独立判断

[两版各十张试渲的取样记录](drape_comparison.json)采用相同的 A02 头位、颈型、照明和相机。对照全身、半身正面、左右正侧、左前 45°、后颈、斜下方和三处发尾近景，并分别核对肩前与披肩支撑。

| 候选 | 两侧发尖离中线，右 / 左 | 发尖低于金扣中心，右 / 左 | 横向落点 |
|---|---|---|---|
| 原横向坐标约束 | 0.104 / 0.106 H | 0.043 / 0.037 H | 更贴近 D02 原发尖横坐标 |
| 三维平衡，A02 采用 | 0.116 / 0.122 H | 0.047 / 0.042 H | 两侧稍向外，尖端稍低 |

正侧面两种方案的鬓发均顺过肩前。三维平衡版在左前 45° 的近侧发尖与扣边之间略有留白，细分叉更易辨认。正面保留了向内收尖的走势。两侧发尖均落在金扣中心下方，和官方半身图相比仍略高。两版最小衣料间距都很小，肩前和金黄披肩承接发束的关系自然。仅按静态结果建议采用三维平衡版。另见[物理抽查](../physics/final.json)。

## 复核

[axis.py](axis.py) 和 [balance.py](balance.py) 使用 [主程序](../../src/probe.py) 导出的 `work/body01.npz` 和 `work/head_all.npy`、[装配矩阵](../../records/transforms.json)及对应的顶点补片。可在本目录依次运行以下命令。前三步需要原始测量数组，临时文件清理后可从指定的原始工程重新导出。第四步只读取保留的 JSON 和 PNG，调用系统 Clang 与 AppKit 排版，不需要加载 Blender。

```sh
python3 -B axis.py ../neck/patch.npz
python3 -B balance.py
python3 -B angle.py
python3 -B diagram.py
python3 -B write_report.py
```

保留两版发束候选实渲时，可用 `python3 -B drape_review.py` 复核记录。如有原截图，可单独用 `python3 -B match.py 原截图路径` 复核机位。交付文件中不含该截图。
"""
(Q/'README.md').write_text(s)
