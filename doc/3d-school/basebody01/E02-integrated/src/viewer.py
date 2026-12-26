"""Adapt the established E02 offline viewer. The historical E02 directory is read-only."""
import shutil
from landmarks import P,B
E=B/'E02'
art=P/'art';art.mkdir(exist_ok=True)
for f in ['viewer-emblem.svg','viewer.css']:shutil.copyfile(E/'art'/f,art/f)
def change(s,a,b):
 assert a in s,a
 return s.replace(a,b,1)
template=(E/'index.html').read_text()
template=template.replace('Megumin_BaseBody_E02.blend','Megumin_BaseBody_E02_Integrated.blend').replace('完整静态身体验收','完整身体 · 双足整合')
template=change(template,'<dt>自动环视','<dt>同机位切换赤足与鞋袜</dt><dd><kbd>Q</kbd></dd>\n      <dt>自动环视')
template=change(template,'<p>对照 E01 K 时，重点检查上颈、手腕和双足的连续性。切至 A03 可核对校服状态的头位、肩斜和腿轴。接缝、UV、遮挡和色板的检查范围见各图说明。</p>','<p>全身环视的两张图来自新工程的两层，按 Q 可在同一机位单独看赤足或鞋袜。「角色比例」可对照 E01 K 和 A03。「原版对照」可复查本次脚型变化。材质环视每 15° 一张，白模覆盖八个水平主角度与全部接续近景。</p>')
template=change(template,'<a href="../E01/index.html#front"','<a href="../E02-F01/continuation/index.html#front/pair/foot" target="_blank" rel="noopener">F01 R2 专项 ↗</a>\n      <a href="../E02/index.html#front" target="_blank" rel="noopener">原 E02 图册 ↗</a>\n      <a href="../E01/index.html#front"')
template=change(template,'<div id="headScale">','<button id="wear" class="btn" hidden title="在同一机位只看赤足或鞋袜 (Q)">切换鞋袜</button>\n        <div id="headScale">')
template=template.replace('已对齐的两图共用 E02 设计骨点。','两图共用整合版的静态标记。脚跟与前掌点标注接地位置。')
(P/'index.html').write_text(template)
s=(E/'art/viewer.js').read_text()
s=change(s,"const ring = rings.get(current.group);","const ring = rings.get(current.group).filter(s => pass!=='clay' && !surface || s.clay);")
s=change(s,"const code = /A03|assembly03/i.test(key) ? 'A03' :", """const code = /原 E02/.test(key) ? '原 E02' : /整合版 · 鞋袜/.test(key) ? '鞋袜' : /A03|assembly03/i.test(key) ? 'A03' :""")
s=change(s,"'#a12451','#a12451'","'#a12451','#a12451','#00878a','#a12451'")
s=change(s,"const reset = changedGroup || options.reset;","const reset = changedGroup && !options.registered || options.reset;")
s=change(s,"const keepAngle = !reset && horizontal(s) && horizontal(current);","const keepAngle = options.registered || !reset && horizontal(s) && horizontal(current);")
s=change(s,"function step(dir) {\n  const list = activeGroup();","""function step(dir) {
  const list = activeGroup().filter(s => pass!=='clay' && !surface || s.clay);""")
s=change(s,"function spinButton() {","""function targetLayer() {
  if (!current || !current.camera || !['全身环视','角色比例'].includes(current.group)) return null;
  const id = current.group==='全身环视' ? 'shoe_'+current.camera : current.camera;
  return byId.get(id);
}
function switchLayer() {
  const shot = targetLayer();
  if (!shot) return;
  show(shot,{mode:'single',pass,alternate:false,surface:false,ruler,joints,registered:true});
}
$('wear').onclick = switchLayer;
function spinButton() {""")
s=change(s,"$('infoTitle').textContent = 'E02 · ' + current.title;","""$('infoTitle').textContent = 'E02 · ' + current.title;
  $('wear').hidden = !targetLayer();
  $('wear').textContent = (current.group==='全身环视'?'只看鞋袜':'只看赤足')+'   Q';""")
s=change(s,"else if (k === 'm' && current.clay)","else if (k === 'q' && targetLayer()) switchLayer();\n  else if (k === 'm' && current.clay)")
s=change(s,"const passName = s => s.colorLabel","const passName = s => s.colorLabel")
(art/'viewer.js').write_text(s)
with (art/'viewer.css').open('a')as sheet:
 sheet.write("""
#wear {width:100%;margin:0 0 9px;background:#f3f8f8;border-color:#cddfdd;color:#126660;height:30px;white-space:pre}
#wear:hover {background:#e2f3ef}
#description {height:auto;max-height:6.3em}
@media (max-height:730px){#wear{margin:0 0 5px;height:26px}#description{max-height:4.5em}}
@media (max-width:390px){.identity span{max-width:139px;overflow:hidden;text-overflow:ellipsis}}
""")
(P/'qa/resources.html').write_text("""<!DOCTYPE html><html lang="zh-Hans"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>离线图片检查 · E02</title><style>body{max-width:740px;margin:9vh auto;padding:0 18px;font:16px/1.7 system-ui;color:#292641}a{color:#92243f} progress{width:100%;accent-color:#168478}</style>
<a href="../index.html">← 完整身体</a><h1>离线图片检查</h1><p>逐一解码本地图片和预览图。可以在此核对文件搬移后的完整性。</p>
<progress value=0></progress><p id="state"></p><ul></ul><script src="../records/gallery.js"></script><script>
const fields=['thumb','color','clay','compare','compareClay','compareAlt','compareAltClay'];
const paths=[...new Set(E02.shots.flatMap(s=>fields.map(k=>s[k])).filter(Boolean))];
const p=document.querySelector('progress');p.max=paths.length;let ok=0;const S=document.querySelector('#state');
(async()=>{for(const link of paths){const img=new Image;img.src='../'+link;try{await img.decode();ok++}
catch(e){const line=document.createElement('li');line.textContent=link;document.querySelector('ul').append(line)}p.value++;S.textContent='已核对 '+p.value+' / '+paths.length}
S.textContent=ok+' / '+paths.length+' 张成功。'+(ok===paths.length?'全部正常。':'请核对以下路径。'); S.dataset.done='1';})();
</script></html>""")
