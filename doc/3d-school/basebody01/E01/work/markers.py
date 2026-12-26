from pathlib import Path
p=Path('src/gallery.py')
s=p.read_text()
s=s.replace('gallery=[]','''gallery=[]
J=json.loads((E/'records/joints.json').read_text())['joints']
paths=[['head','upper_neck','neck','thorax','chest','spine','waist','pelvis']]
for side in ('L','R'):
 paths.extend([['neck']+[f'{k}.{side}' for k in ('clavicle','shoulder','elbow','wrist','palm','middle.mcp','middle.tip')],['pelvis']+[f'{k}.{side}' for k in ('hip','knee','ankle','toe','toe1.tip')]])
def projection(spec):
 def dot(j,k):return sum((j[i]-spec['m'][i][3])*spec['m'][i][k] for i in range(3))
 return {key:[round(.5+dot(J[key]['xyz'],0)*spec['h']/spec['w']/spec['scale'],7),round(.5-dot(J[key]['xyz'],1)/spec['scale'],7)]for key in sorted(set(sum(paths,[])))}
''')
s=s.replace("if clay and (not PARTIAL",'''base=shots.get(id.removeprefix('support_'))
 if base and base['w']==1440 and base['h']==2560:r['points']=projection(base)
 if clay and (not PARTIAL''')
s=s.replace('out=dict(shots=gallery,ruler=ruler','out=dict(shots=gallery,ruler=ruler,chains=paths')
p.write_text(s)
p=Path('index.html')
s=p.read_text().replace('<button id="ruler"', '''<button id="joints" class="btn" title="叠加 E01 静止骨点投影 (J)" hidden>骨点</button>
          <button id="ruler"''').replace('<dt id="rulerHelp">','''<dt>静止骨点投影</dt><dd><kbd>J</kbd></dd>
      <dt id="rulerHelp">''').replace('两条足底线用于区分鞋底与独立足部的接地位置。','两条足底线用于区分鞋底与独立足部的接地位置。按 J 查看 E01 设计骨点的正交投影，蓝绿为角色左侧，莓红为右侧。A03 同尺度画面也使用 E01 的推定骨点。')
p.write_text(s)
p=Path('art/viewer.css')
s=p.read_text().replace('.quick:has(button[hidden]+button[hidden])', '.quick:not(:has(button:not([hidden])))')
s+="""
#joints[aria-pressed=true] {color:#fff;background:#176b69;border-color:#176b69}
.joint-overlay {position:absolute;inset:0;pointer-events:none;overflow:hidden;z-index:2}
.joint-overlay svg {position:absolute;overflow:visible}
.joint-overlay small {position:absolute;right:9px;top:9px;background:#fffe;color:#27394d;padding:3px 8px;border-radius:4px;font-size:11px;line-height:1.55;white-space:nowrap}
.joint-overlay b {color:#007e81}.joint-overlay em {color:#a8274e;font-style:normal}
@media (max-width:1110px){.quick #reference{display:none}}
@media (max-width:740px){.joint-overlay small{font-size:10px;right:3px;top:4px}.quick{gap:2px}.quick button{padding-inline:5px}}
@media (max-width:510px){.quick #joints{width:36px}.quick button#ruler{width:47px}}
"""
p.write_text(s)
p=Path('art/viewer.js')
s=p.read_text().replace('let surface = false, ruler = false;', 'let surface = false, ruler = false, joints = false;')
s=s.replace('function saveHash() {','''function drawJoints(box) {
  if(!current.points) return null;
  const el=node('div','joint-overlay');
  el.setAttribute('aria-hidden','true');
  const points=current.points;
  const vector=(name,attrs,holder)=>{
    const o=document.createElementNS('http://www.w3.org/2000/svg',name);
    for(const [k,v] of Object.entries(attrs))o.setAttribute(k,v);
    holder.append(o);return o
  };
  const svg=vector('svg',{viewBox:'0 0 1440 2560'},el);
  const colors=['#314963','#00878a','#00878a','#a12451','#a12451'];
  for(const [i,chain]of data.chains.entries()) {
    const p=chain.map(k=>[1440*points[k][0],2560*points[k][1]]);
    for(const [line,width]of [['#ffffffda',3.6],[colors[i],1.8]]) {
      vector('polyline',{points:p.map(v=>v.join(',')).join(' '),stroke:line,'stroke-width':width,'vector-effect':'non-scaling-stroke',fill:'none'},svg);
    }
    for (const [j,[cx,cy]]of p.entries()) {
      if(i&&j===0)continue;
      vector('circle',{cx,cy,r:chain[j].includes('tip')?8:13,stroke:'#fff','stroke-width':1.25,'vector-effect':'non-scaling-stroke',fill:colors[i]},svg);
    }
  }
  const label=node('small','','E01 骨点　');label.append(node('b','','左'), ' / ',node('em','','右'));
  el.append(label);box.append(el);return {el,svg};
}
function switchJoints(){
  if(!current.points)return;
  joints=!joints;pressed($('joints'),joints);layout();saveHash()
}
function saveHash() {''')
s=s.replace("if (ruler) flags.push('ruler');","if (ruler) flags.push('ruler');\n  if (joints) flags.push('joints');")
s=s.replace("const guide = flags.includes('ruler');","const guide = flags.includes('ruler'), skeleton = flags.includes('joints');")
s=s.replace("ruler === guide) return;","ruler === guide && joints === skeleton) return;").replace('surface:local, ruler:guide','surface:local, ruler:guide, joints:skeleton')
s=s.replace('  if (items.length > 1) {','  pane.rig=drawJoints(pane.box);\n  if (items.length > 1) {')
s=s.replace('  if (changedGroup) directory();',"""  joints=!!(s.points && (options.joints ?? (!reset && joints)));
  $('joints').hidden=!s.points;pressed($('joints'),joints);
  if (changedGroup) directory();""")
s=s.replace('    if (pane.sheets.at(-1).img === img) placeGuide',"""    if(pane.rig&&pane.sheets.at(-1).img===img){
      const {el,svg}=pane.rig;el.hidden=!joints;
      Object.assign(svg.style,{left:x+'px',top:y+'px',width:rendered[i].width+'px',height:rendered[i].height+'px'});
    }
    if (pane.sheets.at(-1).img === img) placeGuide""")
s=s.replace("$('ruler').onclick = toggleRuler;", "$('ruler').onclick = toggleRuler;\n$('joints').onclick=switchJoints;").replace("else if (k === 'h') toggleRuler();","else if (k === 'h') toggleRuler();\n  else if (k === 'j') switchJoints();")
p.write_text(s)
