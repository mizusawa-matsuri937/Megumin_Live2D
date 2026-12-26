"""Rebuild report.html from the two small diagnostics. All images are linked read-only."""
from pathlib import Path
from html import escape
from html.parser import HTMLParser
from PIL import Image
import json
D=Path(__file__).resolve().parent
d=json.loads((D/'surface_samples.json').read_text())
hdir='../../../stage1g/blender_d02/review/d02/'
bdir='../../stageC/review/C01/'
def chip(color):
    return f'<span class="chip" style="background:{color}"></span><code>{color}</code>'
def table_row(i,label,s):
    rough=s['roughness_p10_p50_p90'][1] if 'roughness_p10_p50_p90' in s else .765
    metal=s['metallic_p10_p50_p90'][1] if 'metallic_p10_p50_p90' in s else 0.
    return f'<tr><th><span class="id">{i}</span>{escape(label)}</th><td>{chip(s["base"])}</td><td>{chip(s["render"])}</td><td>{rough:.3f}</td><td>{metal:.3f}</td></tr>'
def card(name,src,table,crop,points,note):
    rows=[];marks=[]
    with Image.open(D/src) as im:w,h=im.size
    x0,y0,cw,ch=crop
    assert x0>=0 and y0>=0 and x0+cw<=w and y0+ch<=h
    scale=cw/500
    for i,(k,label,dx,dy) in enumerate(points,1):
        s=d[table][k]
        assert s.get('view','front')+'.png'==Path(src).name
        x,y=s['origin_px'];x+=.5;y+=.5
        r=s['radius_px']+.5
        x1=x+dx*scale;y1=y+dy*scale
        assert x0+13*scale<x1<x0+cw-13*scale and y0+13*scale<y1<y0+ch-13*scale
        sx=min(x+r,max(x-r,x1));sy=min(y+r,max(y-r,y1))
        marks.append(f'<g class="mark" transform="translate({x},{y})"><rect x="{-r}" y="{-r}" width="{2*r}" height="{2*r}" fill="none" stroke="#fff" stroke-width="{3.6*scale}"/><rect x="{-r}" y="{-r}" width="{2*r}" height="{2*r}" fill="none" stroke="#332038" stroke-width="{1.55*scale}"/><path d="M {sx-x} {sy-y} L {x1-x} {y1-y}" fill="none" stroke="#fff" stroke-width="{3*scale}"/><path d="M {sx-x} {sy-y} L {x1-x} {y1-y}" fill="none" stroke="#332038" stroke-width="{1.35*scale}"/><circle cx="{x1-x}" cy="{y1-y}" r="{11*scale}" fill="#40283f" stroke="#fff" stroke-width="{1.5*scale}"/><text x="{x1-x}" y="{y1-y+4*scale}" text-anchor="middle" font-weight="600" font-size="{12*scale}" fill="white">{i}</text></g>')
        rows.append(table_row(i,label,s))
    return f"""<article><h2>{escape(name)} <a href="{src}">原图 ↗</a></h2>
<svg role="img" aria-label="{escape(name)}取样框" viewBox="{x0} {y0} {cw} {ch}"><image href="{src}" x="0" y="0" width="{w}" height="{h}"/>{''.join(marks)}</svg>
<div class="scroll"><table><thead><tr><th>位置</th><th>UV 底色</th><th>原实渲</th><th>粗糙度</th><th>金属度</th></tr></thead><tbody>{''.join(rows)}</tbody></table></div>
<p>{escape(note)}</p></article>"""
parts=[
card('D02 · 面部',hdir+'front.png','d02',(270,407,560,448),
 [('chin','下巴',52,0),('jaw_screenL','画左下颌',-47,0),('jaw_screenR','画右下颌',47,0),('bridge','鼻梁',45,0),('flushed_cheek_control','红晕',-45,0)],
 '前四区均在皮肤通道，底色中位值为 RGB 252 / 227.5 / 215。第 5 区仅作红晕对照，未用于身体肤色校准。'),
card('C01 · 颈部及披肩',bdir+'chest.png','c01',(150,0,880,704),
 [('neck_check','颈前',50,0),('pin_gold','胸扣',0,-55),('shawl_gold','披肩',-36,-30),('shawl_cord','编绳',-15,37),('tie_gold','领带斜纹',-46,5)],
 '颈部另一处正面交叉样本为 #F5C5AE，底色只差一个蓝色通道级别。胸扣中部和两处边圈的金属度中位数均低于 0.012。'),
card('C01 · 角色右手',bdir+'handR.png','c01',(0,127,880,704),
 [('middle_R','中指背',-50,-16),('thumb_R','拇指背',49,0),('middle_nail_R','甲面',-45,0),('glove_R','手套',40,-16),('glove_wrist_close_R','腕口',-44,0)],
 '当前腕口可见区域由手套覆盖，不能用它校准腕部肤色。中指背的 19 × 19 屏幕像素命中 99 个不同纹素。'),
card('C01 · 角色左手',bdir+'handL.png','c01',(0,110,880,704),
 [('middle_L','中指背',51,-15),('thumb_L','拇指背',-49,0),('middle_nail_L','甲面',-52,-10),('glove_L','手套',42,0),('glove_wrist_close_L','腕口',-45,0)],
 '中指背同样大小的样本命中 79 个不同纹素。当前手套和皮肤已有响应差异。独立手和手套需要分开的材质控制与实体收边。'),
card('C01 · 腰带及前片',bdir+'chest.png','c01',(290,594,620,496),
 [('belt_silver','银扣',-52,0),('belt_pin','扣针',0,-54),('belt_leather','皮带',15,-50),('belt_hole','带孔',60,0)],
 '银扣金属度接近 1，粗糙度也较高。带孔比周围暗，但这里的底色与皮带很接近。是否真正贯穿仍须看几何。'),
card('C01 · 腿部与靴筒',bdir+'front.png','c01',(40,663,780,624),
 [('thigh_R','右腿',-52,-8),('thigh_L','左腿',52,-8),('wrap_R','右缠带',-56,0),('stocking_L','左长袜',56,0),('boot_R','右靴',-52,0),('boot_L','左靴',52,0)],
 '双腿底色中位数一致。右腿缠带的粗糙度远低于左侧长袜，近景需检查是否显得过亮。靴筒底色一致，粗糙度有小幅差异。')]
styles="""
*{box-sizing:border-box}
body{font:15px/1.65 -apple-system,'PingFang SC',sans-serif;background:#f6f3ef;color:#32252d;margin:0 auto;padding:25px 22px 40px;max-width:1340px}
header{border-top:4px solid #883849;padding:23px 0 8px}h1{font-size:clamp(24px,3vw,38px);letter-spacing:.015em;line-height:1.25;margin:8px 0 16px}
small{color:#864352;font-weight:650;letter-spacing:.10em}
p{margin:.6em 0}header p{max-width:65em}
main{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:22px;margin:18px 0}
article{background:white;border:1px solid #ded6d6;box-shadow:0 3px 7px #35112305;overflow:hidden}
h2{margin:12px 18px;font-size:19px;font-weight:620}
h2 a{float:right;font-size:14px;font-weight:450;margin-top:4px}
a{color:#84364b;text-underline-offset:.2em}
svg{width:100%;display:block;background:#e6e8ee}
table{width:100%;border-collapse:collapse;white-space:nowrap;font-size:14px}
th,td{padding:6px 5px;text-align:center;font-weight:450;font-variant-numeric:tabular-nums}
th:first-child{text-align:left;padding-left:12px}
thead th{font-size:13px;background:#f1eeee;color:#584453}
tbody tr+tr{border-top:1px solid #ede9e8}
code{font-size:13px}
.scroll{overflow:auto}
.id{font-size:12px;display:inline-block;border-radius:50%;margin-right:6px;background:#40283f;color:white;line-height:20px;text-align:center;width:20px;height:20px}
.chip{display:inline-block;width:17px;height:17px;border-radius:4px;border:1px solid #41204320;margin-right:6px;vertical-align:middle}
article p{font-size:14px;color:#62545c;padding:11px 16px;margin:0;border-top:1px solid #e8e5e3}
label{font-weight:600;cursor:pointer}input{accent-color:#84364b;cursor:pointer;vertical-align:middle;margin:0 7px 0 0}
#pins:not(:checked)~main .mark{display:none}
footer{padding:14px 0;border-top:1px solid #c3b6b9;font-size:14px;color:#614958}
@media(max-width:1020px){main{grid-template-columns:1fr}body{max-width:730px}}
@media(max-width:540px){body{padding:12px 8px}table,code,thead th{font-size:12px}.chip{width:12px;height:12px;margin-right:3px}.id{margin-right:4px;line-height:16px;width:16px;height:16px}th,td{padding:5px 3px}th:first-child{padding-left:5px}}
"""
page=f"""<!doctype html><html lang="zh-Hans"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>红魔校服 · 材质取样</title><style>{styles}</style>
<header><small>C2-1　/　材质取样　·　只读诊断</small><h1>颈部和手指的底色更暖，粗糙度更低</h1>
<p>从原相机的画面像素沿射线找到首个模型表面，插值 UV，读取底色和材质通道。D02 皮肤粗糙度为 0.765，C01 颈部及两手中指为 0.326 至 0.392。固定灯光后宜先校准皮肤响应，再评估底色偏差。</p>
<p>方框标出实测位置。表中为逐通道中位数，两个色块分别显示原贴图底色和各自实渲。两套灯光、物体尺度和观察角度不同，实渲色块不宜直接当作调色目标。</p></header>
<input type="checkbox" id="pins" checked><label for="pins">显示取样框</label><main>{''.join(parts)}</main>
<footer>六个视窗分别引用已验收头部和首轮身体的实渲，保留原图像素及色彩。未合体，未精修。　<a href="README.md">方法与限制</a>　<a href="surface_samples.json">取样数据</a>　<a href="d02_graph.json">D02 节点与灯光</a></footer></html>"""
class Verify(HTMLParser):
    def handle_starttag(self,tag,attrs):
        for k,v in attrs:
            if k=='href':
                assert (D/v).exists(),v
Verify().feed(page)
(D/'report.html').write_text(page)
print('Audit report',len(parts),'cards')
