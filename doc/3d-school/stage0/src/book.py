"""A local, independent proof book. The only embedded media are the four measured plates."""
from pathlib import Path
from base64 import b64encode
D=Path(__file__).resolve().parents[1]
records=[
 ('比例校准','01-proportions','请先核对脸与帽的关系','按含帽总高 1.640 m 对齐。建议以图 01 的帽檐宽 625 mm、侧向跨度 590 mm 起步。脸部保留现役眼神与约 90 mm 瞳距。'),
 ('四视对齐','02-views','保留侧背的不确定性','两张侧视给出的帽檐深度接近。正背宽度仍有差异，下一阶段应以同一顶帽子在四个方向复核。'),
 ('姿势取样','03-poses','将神态与比例分开看','默认正面用于五官取样，待机和得意只用来复核表演。三张均为原始校服模型的离线输出。'),
 ('技术验证','04-vrm','独立试件完成双端回读','机器人只验证格式、尺度、侧别、T 姿、材质、单眼、元音和摆链。基础格式检查有 8 项材质多扩展警告，正式角色仍要复验。')]
buttons=''.join(f'<button type="button" aria-pressed="{str(i==0).lower()}" data-i="{i}"><span>0{i+1}</span> {a}</button>' for i,(a,*_) in enumerate(records))
sheets=''
for i,(a,f,h,detail) in enumerate(records):
    data=b64encode((D/'proof'/(f+'.png')).read_bytes()).decode()
    sheets+=f'<section {"" if i==0 else "hidden"}><div class="scroll"><img alt="{a}" width="2100" height="1400" src="data:image/png;base64,{data}"></div><div class="desc"><b>{h}</b><p>{detail}</p></div></section>'
template="""<!doctype html>
<html lang="zh-Hans"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>惠惠 · 红魔校服 | 第 0 阶段评审</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#eae7e3;color:#292535;font:16px/1.65 -apple-system,"PingFang SC","Hiragino Sans GB",sans-serif}
main{max-width:1430px;width:95%;margin:0 auto;padding:24px 0}
header,nav,.desc,footer{display:flex;align-items:center;gap:18px;justify-content:space-between}
h1{font-size:clamp(21px,3.3vw,33px);line-height:1.3;margin:0 0 4px;letter-spacing:.03em}
header small{color:#94404a;letter-spacing:.15em;font-size:13px;font-weight:600}
nav{gap:5px;margin:22px 0 14px;justify-content:flex-start;flex-wrap:wrap}
button{appearance:none;cursor:pointer;background:transparent;font:inherit;font-size:15px;color:inherit;border:1px solid transparent;border-radius:6px;padding:8px 14px}
button:hover{border-color:#b4a8a0}button[aria-pressed=true]{background:#382d37;color:#fff}
button span{font:13px Menlo,monospace;color:#ab5860;margin-right:7px}button[aria-pressed=true] span{color:#ffb6ac}
#zoom{margin-left:auto;border-color:#aea7a1}
section{box-shadow:0 4px 18px #4635330d;border-radius:6px;overflow:hidden;background:#fcfaf6}
.scroll{overflow-x:auto}img{display:block;width:100%;height:auto}body.large img{width:2100px}
.desc{padding:20px 3.4%;background:#f6f1eb;justify-content:flex-start;align-items:baseline}.desc b{flex:none;color:#923d42}.desc p{margin:0;font-size:15px}
footer{font-size:14px;color:#665f67;padding:19px 0}header b{font-size:14px;color:#973c48;white-space:nowrap}
@media(max-width:740px){.desc,footer,header{display:block}nav button{font-size:14px;padding:6px 8px}#zoom{margin:0}header b{display:inline-block;margin-top:6px}.desc p{margin-top:5px}}
@media print{header,nav,footer{display:none}main{width:100%;padding:0}section[hidden],section{display:block;box-shadow:none;break-after:page}section:last-of-type{break-after:auto}.desc{padding:8px}body.large img{width:100%}@page{size:A4 landscape;margin:8mm}}
</style></head>
<body><main>
<header><div><small>STAGE 00　/　SCHOOL OUTFIT</small><h1>惠惠 · 红魔校服</h1></div><b>比例与技术复核　/　待确认</b></header>
<nav aria-label="图册章节">@@NAV@@<button id="zoom" type="button">原图尺寸</button></nav>
<div aria-live="polite">@@PLATES@@</div>
<footer><span>人物图来自校服设定包和现役 Live2D。三维试件仅用于技术验证。</span><span>2026.12.18　·　← → 切换</span></footer>
</main>
<script>
let i=0
const buttons=[...document.querySelectorAll('[data-i]')],pages=[...document.querySelectorAll('section')],zoom=document.getElementById('zoom')
function fit(v){document.body.classList.toggle('large',v);zoom.textContent=v?'适应窗口':'原图尺寸'}
function show(n){i=(n+pages.length)%pages.length;fit(false);pages.forEach((el,k)=>{el.hidden=k!==i;buttons[k].setAttribute('aria-pressed',String(k===i))})}
buttons.forEach((b,k)=>b.addEventListener('click',()=>show(k)))
zoom.addEventListener('click',()=>fit(!document.body.classList.contains('large')))
window.addEventListener('keydown',e=>{if(e.ctrlKey||e.metaKey||e.altKey)return;if(e.key==='ArrowLeft')show(i-1);if(e.key==='ArrowRight')show(i+1);if(e.key==='Escape')fit(false)})
</script></body></html>"""
(D/'review.html').write_text(template.replace('@@NAV@@',buttons).replace('@@PLATES@@',sheets))
