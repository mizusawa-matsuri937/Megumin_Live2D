from pathlib import Path
import re,html
E=Path(__file__).resolve().parents[1]
def rich(raw):
 t=html.escape(raw)
 t=re.sub(r'\*\*(.*?)\*\*',r'<strong>\1</strong>',t)
 t=re.sub(r'\x60([^\x60]+)\x60',r'<code>\1</code>',t)
 t=re.sub(r'\[([^\]]+)\]\(([^)]+)\)',r'<a href="\2">\1</a>',t)
 return t
def article(t):
 out=[];lines=t.splitlines();i=0;count=0;links=[]
 while i<len(lines):
  l=lines[i];i+=1
  if not l:continue
  if l.startswith('# '):continue
  if l.startswith('## '):
   if count:out.append('</section>')
   count+=1;label=rich(l[3:]);links.append(f'<a href="#s{count}"><i>0{count}</i> {label}</a>')
   out.append(f'<section id="s{count}"><h2><i>0{count}</i> {label}</h2>')
   if count==1:out.append('''<div class="pictures"><a href="index.html#front/pair"><img src="../../assembly03/review/color/front.png" alt="A03"><b>A03　校服定稿</b></a><a href="index.html#flat_front"><img src="review/color/flat_front.png" alt="K 足底"><b>K　独立足底</b></a><a href="index.html#support_front/pair"><img src="review/color/front.png" alt="K 低帮鞋"><b>K　穿鞋状态</b></a></div>''')
   if count==3:out.append('''<div class="pictures"><a href="index.html#neckL/pair"><img src="review/color/neckL.png" alt="上颈"><b>上颈与鬓发</b></a><a href="index.html#cuffL"><img src="review/color/cuffL.png" alt="袖腔"><b>左腕与内衬</b></a><a href="index.html#rod"><img src="review/color/rod.png" alt="握杆"><b>对掌与握杆</b></a></div>''')
  elif l.startswith('|'):
   out.append('<div class="table"><table>');header=True
   while True:
    tr='th' if header else 'td'
    if '---' not in l:out.append('<tr>'+''.join(f'<{tr}>'+rich(v.strip())+f'</{tr}>' for v in l[1:-1].split('|'))+'</tr>')
    header=False
    if i>=len(lines) or not lines[i].startswith('|'):break
    l=lines[i];i+=1
   out.append('</table></div>')
  elif l.startswith('- '):
   out.append('<ul>')
   while True:
    out.append('<li>'+rich(l[2:])+'</li>')
    if i>=len(lines) or not lines[i].startswith('- '):break
    l=lines[i];i+=1
   out.append('</ul>')
  else:out.append('<p>'+rich(l)+'</p>')
 out.append('</section>')
 return '\n'.join(out),''.join(links)
body,toc=article((E/'README.md').read_text())
page="""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>惠惠 · E01 制作与复核</title><link rel="icon" href="art/viewer-emblem.svg">
<style>
:root{font:16px/1.85 -apple-system,BlinkMacSystemFont,'PingFang SC','Microsoft Yahei',sans-serif;--wine:#872844;--ink:#223346;--line:#dfe4ec;color:var(--ink);background:#f5f7fa}
body{margin:0}header{background:#fff;border-bottom:1px solid var(--line)}.bar{display:flex;gap:16px;align-items:center;max-width:1260px;padding:14px 36px;margin:auto}.bar img{width:35px}.bar b{margin-right:auto}
a{color:var(--wine);text-decoration:none}a:hover{text-decoration:underline}a:focus-visible{outline:3px solid #1d7a7b}.back{background:var(--wine);padding:6px 18px;color:white;border-radius:7px}
main{max-width:1260px;margin:32px auto;display:grid;grid-template-columns:230px minmax(0,1fr);padding:0 36px;gap:26px}aside{position:sticky;top:22px;align-self:start;font-size:14px}aside a{display:block;padding:8px;border-radius:6px;color:#345}aside a:hover{background:#f8e5ed;text-decoration:none}aside b{display:block;margin:8px;color:#63738a;font-size:13px}aside p{padding:12px 8px 0;border-top:1px solid var(--line)}aside p a{font-size:13px;padding:5px 0;color:#245e64}
article{background:white;border:1px solid var(--line);padding:36px 44px;border-radius:15px;overflow-wrap:anywhere;min-width:0}h1{font-size:clamp(29px,3.5vw,42px);letter-spacing:-.02em;line-height:1.3;margin:.3em 0}small{color:#116860;letter-spacing:.13em;font-weight:600}
section{padding-top:15px;margin-top:28px;border-top:1px solid var(--line);scroll-margin-top:8px}
h2{font-size:24px;line-height:1.32}i{font:550 .83em ui-monospace,monospace;color:var(--wine);padding-right:6px}
.pictures{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;margin:22px 0}.pictures a{border-radius:8px;overflow:hidden;background:#e9edf4;display:flex;flex-direction:column}.pictures img{width:100%;height:auto;display:block}.pictures b{display:block;padding:7px;text-align:center;font-weight:520;font-size:14px}
.table{border:1px solid var(--line);border-radius:8px;overflow:auto;margin:20px 0}table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums;font-size:15px;line-height:1.6}td,th{padding:12px 14px;text-align:left;vertical-align:top}th{background:#edf2f8}td{border-top:1px solid var(--line)}td:first-child{font-weight:550;width:28%}tr:nth-child(even){background:#fbfcfd}ul{padding-left:1.35rem}li{margin:12px 0}li::marker{color:var(--wine)}code{font-size:.9em;background:#f2f4f8;border-radius:5px;padding:3px 5px}
@media(max-width:980px){main{display:block;padding:0 12px;margin:12px auto}aside{position:static;display:flex;overflow:auto;margin-bottom:12px}aside b,aside p{display:none}aside a{white-space:nowrap}article{padding:22px}.bar{padding:12px 18px}.pictures b{font-size:12px}}@media(max-width:600px){.bar img,.bar a:not(.back){display:none}.bar{font-size:14px}article{padding:14px}h2{font-size:21px}.pictures{gap:4px}.pictures b{font-size:11px}td,th{font-size:13px;padding:9px 7px}}@media print{aside,header{display:none}main{display:block;margin:0;padding:0}article{padding:0;border:none}tr,li,.pictures{break-inside:avoid}h2{break-after:avoid}}
</style></head><body><header><div class="bar"><img src="art/viewer-emblem.svg" alt=""><b>惠惠 · 标准身体</b><a href="README.md">Markdown</a><a href="qa/resources.html">图片自检</a><a href="index.html#front" class="back">返回图册</a></div></header>
<main><aside><b>制作与复核</b>"""+toc+"""<p><a href="index.html#front/pair/ruler">对照 A03 ↗</a><a href="index.html#support_front/pair">穿鞋前后 ↗</a><a href="index.html#alt_front/pair">比较 K 与 S ↗</a><a href="index.html#rod/pair">检查握杆 ↗</a></p></aside>
<article><small>阶段 E　/　静态造型与接口</small><h1>E01 · 身体比例与左腕试件</h1>"""+body+"""</article></main></body></html>"""
(E/'report.html').write_text(page)
