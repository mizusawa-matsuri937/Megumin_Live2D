// Classic scripts keep this page usable on file://, without a local web server.
(() => {
'use strict';

const $ = id => document.getElementById(id);
const app = $('app'), stage = $('stage'), panels = $('panels'), rail = $('list');
const error = $('error'), loading = $('loading');
const small = matchMedia('(max-width:940px)');
const clamp = (n, low = 0, high = 1) => Math.max(low, Math.min(high, n));
const pad = n => String(n).padStart(2, '0');
const pressed = (button, yes) => button.setAttribute('aria-pressed', String(!!yes));
const node = (tag, cls, text) => {
  const el = document.createElement(tag);
  if (cls) el.className = cls;
  if (text) el.textContent = text;
  return el;
};
function icon(name) {
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg'), use = document.createElementNS(ns, 'use');
  svg.setAttribute('aria-hidden', 'true');
  use.setAttribute('href', '#i-' + name);
  svg.append(use);
  return svg;
}
const data = window.E02 || {};
const shots = (Array.isArray(data.shots) ? data.shots : [])
  .filter(s => s && s.id != null && s.group && s.color)
  .map(s => ({...s, id:String(s.id), title:s.title || String(s.id)}));
const groups = new Map(), rings = new Map(), byId = new Map();
for (const s of shots) {
  byId.set(s.id, s);
  if (!groups.has(s.group)) groups.set(s.group, []);
  groups.get(s.group).push(s);
}
if (!shots.length || shots.length !== data.shots.length || byId.size !== shots.length) {
  $('why').textContent = !shots.length ?
    '无法读取视图清单。请确认 records/gallery.js 与验收页一起保存。' :
    byId.size !== shots.length ? '视图编号重复，请检查 records/gallery.js。' :
    '个别视图缺少编号、分类或主图路径，请检查 records/gallery.js。';
  error.hidden = false;
  $('retry').onclick = () => location.reload();
  return;
}

// Yaw is only defined on the horizontal orbit. Keep the list in editorial order
// and the turntable in angular order, starting towards the same side as the list.
const wrap = a => (a % 360 + 360) % 360;
const horizontal = s => Number.isFinite(s.angle) && !s.elevation && s.spin !== false;
for (const [group, list] of groups) {
  const ring = list.filter(horizontal);
  if(group==='后颈修复'){rings.set(group,ring);continue}
  const sense = ring[1] && wrap(ring[1].angle - ring[0].angle) > 180 ? -1 : 1;
  rings.set(group, ring.sort((a,b) => wrap(sense*a.angle) - wrap(sense*b.angle)));
}
const home = byId.get('neck_r120') || shots[0];
const validModes = ['single','pair','slide'];
const hasPair = s => !!(s.compare || s.clay);
const defaultMode = s => validModes.includes(s.defaultMode) ? s.defaultMode :
  (s.compare && /对照|对比/.test(s.group) ? 'pair' : 'single');
const withOffset = (list, from, offset) => list[((from + offset) % list.length + list.length) % list.length];
const fitView = () => ({kind:'fit', factor:1, u:.5, v:.5});
let view = fitView(), cut = .5;
let current, pass, mode, playing = false, sequence = 0;
let surface = false, ruler = false, joints = false, alternate = false;
let timer, waitNotice, prefetch, panes = [], divider = null;
let folded = false, focus = false, drawer = false;
const buttons = new Map(), groupButtons = new Map();
// The same E02 frame can use the accepted E01 K and the A03 school outfit.
// Alignment is checked separately for each reference, never inferred from title.
const unaligned = [new Set(shots.filter(s => s.aligned === false)),
                   new Set(shots.filter(s => s.compareAltAligned === false))];
const hasAlternate = s => !!(s.compare && s.compareAlt);
const altIndex = s => Number(alternate && hasAlternate(s));
const mismatched = s => unaligned[altIndex(s)].has(s);
$('versionHelp').hidden = !shots.some(hasAlternate);
const useReference = () => mode !== 'single' && current.compare && !surface;
const canSlide = s => hasPair(s) && (surface || !mismatched(s));
const activeGroup = () => groups.get(current.group);
const orbit = () => {
  const ring = rings.get(current.group).filter(s => pass!=='clay' && !surface || s.clay);
  if (!useReference()) return ring;
  // Never swap a missing A03 reference for a white pass halfway through a spin.
  return ring.filter(s => s.compare && (!alternate || hasAlternate(s)) && (mode !== 'slide' || canSlide(s)));
};
const canOrbit = () => orbit().length > 1;
const atOrbit = () => canOrbit() && orbit().includes(current);

// Measured A03 Z levels. Ruler display requires an expressly calibrated camera.
const topZ = 1.1555, head = .205;
const rulerFor = s => s.ruler === false ? null : s.ruler || (horizontal(s) ? data.ruler : null);
const calibrated = s => {
  const spec = rulerFor(s);
  return !!(spec && spec.spanZ > 0 && Number.isFinite(spec.centerZ) && Number.isFinite(spec.soleZ));
};
$('rulerHelp').hidden = $('rulerText').hidden = !shots.some(calibrated);
function makeGuide(box) {
  if (!calibrated(current)) return null;
  const spec = rulerFor(current);
  const guide = node('div','guide');
  guide.setAttribute('aria-hidden','true');
  const marks = [
    [topZ,'发顶 · 0 H','origin'], [topZ-head,'下颏 · 1 H','origin'],
    ...[2,3,4,5].map(i => [topZ - head*i, i+' H','']),
    [0,'外底 · '+(topZ/head).toFixed(4)+' H','origin'],
    [spec.soleZ, '足底 · '+((topZ-spec.soleZ)/head).toFixed(4)+' H','sole']
  ];
  for (const [z,label,kind] of marks) {
    const mark = node('div','tick '+kind);
    mark.dataset.v = String(.5 + (spec.centerZ-z) / spec.spanZ);
    mark.append(node('span','',label));
    guide.append(mark);
  }
  box.append(guide);
  return guide;
}
function placeGuide(guide,g) {
  if (!guide) return;
  guide.hidden = !ruler;
  if (!ruler) return;
  guide.classList.toggle('compact',g.W<350);
  guide.classList.toggle('tiny',g.W<185 || g.H<155);
  for (const mark of guide.children) {
    const y = g.top + Number(mark.dataset.v)*g.height;
    mark.hidden = y<0 || y>g.H;
    mark.style.top = y+'px';
    mark.firstElementChild.style.transform = 'translateY('+(clamp(y,10,g.H-10)-y)+'px)';
  }
}
function rulerReadout() {
  const panel = $('measurements');
  panel.hidden = !calibrated(current);
  $('ruler').hidden = panel.hidden;
  pressed($('ruler'),ruler);
  if (panel.hidden) return;
  const {soleZ} = rulerFor(current);
  const table = node('dl');
  for (const [name,value] of [
    ['发顶 / 下颏 Z','1.1555 / 0.9505 BU'],
    ['穿鞋脱帽',(topZ/head).toFixed(4)+' H'],
    ['E02 独立足底 Z',soleZ.toFixed(5)+' BU'],
    ['E02 足底至发顶',((topZ-soleZ)/head).toFixed(4)+' H']
  ]) table.append(node('dt','',name),node('dd','',value));
  panel.replaceChildren(table);
}
function toggleRuler() {
  if (!calibrated(current)) return;
  ruler = !ruler;
  pressed($('ruler'),ruler);
  layout(); saveHash();
}

function hasJoints(shot) {
  return !!(shot.points && Array.isArray(data.chains) && data.chains.length);
}
function drawJoints(box) {
  if(!hasJoints(current)) return null;
  const el=node('div','joint-overlay');
  el.setAttribute('aria-hidden','true');
  const points=current.points;
  const vector=(name,attrs,holder)=>{
    const o=document.createElementNS('http://www.w3.org/2000/svg',name);
    for(const [k,v] of Object.entries(attrs))o.setAttribute(k,v);
    holder.append(o);return o
  };
  const svg=vector('svg',{viewBox:'0 0 1440 2560', preserveAspectRatio:'none'},el);
  const colors=['#314963','#00878a','#00878a','#a12451','#a12451','#00878a','#a12451'];
  for(const [i,chain]of data.chains.entries()) {
    if (!chain.every(k => Array.isArray(points[k]) && points[k].every(Number.isFinite))) continue;
    const p=chain.map(k=>[1440*points[k][0],2560*points[k][1]]);
    const color = colors[i] || colors[0];
    for(const [line,width]of [['#ffffffda',3.6],[color,1.8]]) {
      vector('polyline',{points:p.map(v=>v.join(',')).join(' '),stroke:line,'stroke-width':width,'vector-effect':'non-scaling-stroke',fill:'none'},svg);
    }
    for (const [j,[cx,cy]]of p.entries()) {
      if(i&&j===0)continue;
      vector('circle',{cx,cy,r:chain[j].includes('tip')?8:13,stroke:'#fff','stroke-width':1.25,'vector-effect':'non-scaling-stroke',fill:color},svg);
    }
  }
  const label=node('small','','N01 骨点　');label.append(node('b','','左'), ' / ',node('em','','右'));
  el.append(label);box.append(el);return {el,svg};
}
function switchJoints(){
  if(!hasJoints(current))return;
  joints=!joints;pressed($('joints'),joints);layout();saveHash()
}
function saveHash() {
  const flags = [encodeURIComponent(current.id)];
  if (mode !== 'single' || mode !== defaultMode(current)) flags.push(mode);
  if (alternate) flags.push('alt');
  if (surface) flags.push('surface');
  if (pass === 'clay') flags.push('clay');
  if (ruler) flags.push('ruler');
  if (joints) flags.push('joints');
  const hash = '#' + flags.join('/');
  if (hash === location.hash) return;
  try { history.replaceState(null, '', hash); } catch { location.hash = hash; }
}
function readHash() {
  const [id, ...flags] = location.hash.slice(1).split('/');
  let s;
  try { s = byId.get(decodeURIComponent(id)); } catch {}
  s ||= home;
  const m = flags.find(f => validModes.includes(f)) || defaultMode(s);
  const p = flags.includes('clay') ? 'clay' : 'color';
  const local = flags.includes('surface');
  const guide = flags.includes('ruler'), skeleton = flags.includes('joints');
  const alt = flags.includes('alt') && hasAlternate(s);
  if (current === s && mode === m && pass === p && local === surface && guide === ruler &&
      skeleton === joints && alt === alternate) return;
  show(s, {mode:m, pass:p, reset:true, surface:local, alternate:alt, ruler:guide, joints:skeleton});
}
function reveal() {
  const b = buttons.get(current);
  if (!b || !rail.clientHeight) return;
  const r = rail.getBoundingClientRect(), a = b.getBoundingClientRect();
  if (a.top < r.top) rail.scrollTop += a.top - r.top - 2;
  else if (a.bottom > r.bottom) rail.scrollTop += a.bottom - r.bottom + 2;
}
function menu(open = false) {
  const overlay = small.matches || focus;
  const wasDrawer = drawer;
  drawer = open && overlay;
  app.classList.toggle('drawer', drawer);
  app.classList.toggle('folded', overlay || folded);
  $('veil').hidden = !drawer;
  $('railToggle').setAttribute('aria-expanded', String(overlay ? drawer : !folded));
  if (wasDrawer && !drawer) $('railToggle').focus({preventScroll:true});
  if (drawer) {
    pause();
    buttons.get(current)?.focus({preventScroll:true});
  }
  reveal();
}
function selectGroup(name) {
  if (!groups.has(name)) return;
  const first = groups.get(name)[0];
  show(first, {reset:true});
  menu();
}
for (const [name, list] of groups) {
  const b = node('button', '', name);
  b.dataset.group = name;
  b.title = name + ' · ' + list.length + ' 个视图';
  b.onclick = () => selectGroup(name);
  $('groups').append(b);
  groupButtons.set(name,b);
  const opt = node('option','', name);
  opt.value = name;
  $('jump').append(opt);
}
const thumbs = new IntersectionObserver(entries => {
  for (const {target:img, isIntersecting} of entries) {
    if (!img.isConnected) continue;
    if (isIntersecting) {
      if (!img.hasAttribute('src')) img.src = img.dataset.source;
    } else if (img.dataset.large) {
      img.removeAttribute('src');
    }
  }
}, {root:rail, rootMargin:'90px 0px'});
function directory() {
  thumbs.disconnect();
  buttons.clear();
  const fragment = document.createDocumentFragment();
  activeGroup().forEach((s, i) => {
    const button = node('button', 'camera');
    button.dataset.id = s.id;
    button.title = s.title;
    const holder = node('span','thumb'), img = new Image();
    img.alt = ''; img.draggable = false;
    img.decoding = 'async'; img.fetchPriority = 'low';
    img.dataset.source = s.thumb || s.color;
    if (!s.thumb) img.dataset.large = '1';
    img.onerror = () => {
      if (!img.hasAttribute('src')) return;
      if (img.dataset.large) {img.hidden = true;return}
      img.dataset.large = '1'; img.dataset.source = s.color; img.src = s.color;
    };
    holder.append(img);
    button.append(holder, node('span','label',s.title), node('span','number',pad(i+1)));
    button.onclick = () => { show(s); if (drawer) menu(); };
    fragment.append(button);
    buttons.set(s,button);
  });
  rail.replaceChildren(fragment);
  rail.scrollTop = 0;
  rail.querySelectorAll('img').forEach(img => thumbs.observe(img));
  $('total').textContent = pad(activeGroup().length);
  $('jump').value = current.group;
  for (const [name, b] of groupButtons) pressed(b, current.group === name);
  groupButtons.get(current.group).scrollIntoView({inline:'nearest',block:'nearest'});
}
$('jump').onchange = e => {selectGroup(e.target.value);e.target.blur()};
$('railToggle').onclick = () => {
  if (focus || small.matches) menu(!drawer);
  else {folded = !folded;menu()}
};
$('closeRail').onclick = $('veil').onclick = () => menu();
small.onchange = () => menu();

// Keep only the visible pair and a small number of neighboring decoded images.
const decoded = new Map();
function request(url, priority = 'high') {
  const cached = decoded.get(url);
  if (cached) {
    decoded.delete(url); decoded.set(url, cached);
    return cached;
  }
  const img = new Image();
  img.decoding = 'async'; img.fetchPriority = priority; img.draggable = false;
  const ready = new Promise((resolve, reject) => {
    img.onload = async () => {
      img.onload = img.onerror = null;
      try { await img.decode(); } catch {}
      if (img.naturalWidth && img.naturalHeight) resolve(img);
      else reject(new Error('无法解码 ' + url));
    };
    img.onerror = () => {
      img.onload = img.onerror = null;
      reject(new Error('无法读取 ' + url));
    };
    img.src = url;
  });
  decoded.set(url, ready);
  ready.catch(() => { if (decoded.get(url) === ready) decoded.delete(url); });
  if (decoded.size > 6) decoded.delete(decoded.keys().next().value);
  return ready;
}
const passName = s => s.colorLabel || (s.clay ? '材质' : '原图');
function referenceFor(s, second = !!altIndex(s)) {
  const url = second ? s.compareAlt : s.compare;
  const clay = second ? s.compareAltClay : s.compareClay;
  const title = second ? s.compareAltTitle : s.compareTitle;
  const key = (title || '') + ' ' + (url || '');
  const code = /修复前/.test(key) ? '修复前' : /原 E02/.test(key) ? '原 E02' : /N01 · 鞋袜/.test(key) ? '鞋袜' : /A03|assembly03/i.test(key) ? 'A03' :
               /E01/i.test(key) ? 'E01 K' : '参照';
  const label = title || (code === 'A03' ? 'A03 · 校服' : code === 'E01 K' ? 'E01 · K' : '参照图');
  return {url,clay,label,code};
}
const labelOf = s => referenceFor(s).label;
const refShort = s => referenceFor(s).code;
function sources(s, p, m) {
  const white = p === 'clay' && s.clay;
  const main = s.mainTitle || 'N01';
  const result = [{
    url:white || s.color,
    label:main+' · '+(white ? '白模' : passName(s)),
    main:true
  }];
  if (m !== 'single' && hasPair(s)) {
    if (s.compare && !surface) {
      const ref = referenceFor(s);
      const refWhite = white && ref.clay;
      result.unshift({
        url:refWhite || ref.url,
        label:ref.label+(refWhite ? ' · 白模' : ref.clay ? ' · 材质' : '')
      });
    } else result.unshift({url:white ? s.color : s.clay, label:main+' · '+(white ? passName(s) : '白模')});
  }
  return result;
}
function warm() {
  if (document.hidden || !error.hidden) return;
  const list = atOrbit() ? orbit() : activeGroup(), i = list.indexOf(current);
  const urls = new Set();
  for (const offset of [1,-1]) {
    const s = withOffset(list,i,offset);
    for (const item of sources(s,pass,mode)) urls.add(item.url);
  }
  for (const url of urls) request(url, 'low').catch(() => {});
}

function buildPane(items, imgs) {
  const pane = {frame:node('figure','pane'), box:node('div','viewport'), sheets:[]};
  if (mode !== 'single') {
    const legend = node('figcaption','legend');
    for (const item of items) {
      const badge = node('span','badge' + (item.main ? ' current' : ''), item.label);
      badge.title = item.label;
      legend.append(badge);
    }
    pane.frame.append(legend);
  }
  pane.frame.append(pane.box);
  items.forEach((item,i) => {
    const layer = node('div','layer'+(i ? ' comparison' : ''));
    const img = imgs[i];
    img.alt = item.label + ' · ' + current.title;
    layer.append(img);
    pane.box.append(layer);
    pane.sheets.push({img,w:img.naturalWidth,h:img.naturalHeight,pane,item});
  });
  pane.guide = items.length === 1 && !items[0].main && useReference() && mismatched(current) ?
    null : makeGuide(pane.box);
  pane.rig = items.length === 1 && !items[0].main && useReference() && mismatched(current) ?
    null : drawJoints(pane.box);
  if (items.length > 1) {
    divider = node('div','divider');
    divider.tabIndex = 0;
    divider.setAttribute('role','slider');
    divider.setAttribute('aria-label','分界线，左为' + items[0].label + '，右为' + items[1].label);
    divider.setAttribute('aria-valuemin','0'); divider.setAttribute('aria-valuemax','100');
    divider.append(icon('slide'));
    divider.addEventListener('pointerdown',beginDivider);
    divider.onkeydown = e => {
      const positions = {ArrowLeft:cut-.02, ArrowRight:cut+.02, Home:0, End:1, Enter:.5};
      if (!Object.hasOwn(positions,e.key)) return;
      e.preventDefault(); e.stopPropagation(); setCut(positions[e.key]);
    };
    pane.box.append(divider);
  }
  return pane;
}
function compareVersion(second) {
  if (!hasAlternate(current)) return;
  show(current,{mode:mode === 'single' ? 'pair' : mode, alternate:second, surface:false});
}
function versionBar() {
  $('versions').hidden = !hasAlternate(current);
  if ($('versions').hidden) return;
  for (const [button,second] of [[$('baseline'),false],[$('alternate'),true]]) {
    const {code,label} = referenceFor(current,second);
    button.textContent = code === '参照' ? (second ? '参照 2' : '参照 1') : code;
    button.title = '对照 ' + label + ' (V)';
    button.setAttribute('aria-label', button.title);
    pressed(button, useReference() && second === alternate);
  }
}
function changeReference() {
  if (!current.compare) return;
  if (mode !== 'single' && !current.clay) return;
  show(current,{mode:mode === 'single' ? 'pair' : mode, surface:mode !== 'single' && !surface});
}
function caption() {
  const group = activeGroup(), count = pad(group.indexOf(current)+1);
  for (const [s,b] of buttons) pressed(b, current === s);
  const version = current.compare ? refShort(current) : '';
  const ref = $('reference');
  versionBar();
  ref.hidden = !current.compare || mode !== 'single' && !current.clay ||
               hasAlternate(current) && (mode === 'single' || surface);
  ref.querySelector('span').textContent = mode === 'single' || surface ?
    (version === '参照' ? '版本对照' : version + ' 对照') : '同版白模';
  ref.title = (mode === 'single' || surface ? '对照 '+labelOf(current) : '对照当前版本的材质和白模')+' (B)';
  ref.setAttribute('aria-label',ref.title);
  $('index').textContent = count;
  $('groupName').textContent = current.group;
  $('position').textContent = count+' / '+pad(group.length);
  $('shot').title = $('shot').textContent = current.title;
  $('infoTitle').textContent = 'N01 · ' + current.title;
  $('wear').hidden = !targetLayer();
  $('wear').textContent = (current.group==='全身环视'?'只看鞋袜':'只看赤足')+'   Q';
  const fallback = atOrbit() ? '水平拖动逐帧环视，滚轮放大查看细节。' :
    '可用滚轮缩放，双击放大或还原。';
  const note = useReference() && mismatched(current) ? '两图构图不同，各自适应窗口。' :
    surface ? '两图来自当前版本，按 B 返回版本对照。' : '';
  $('description').textContent = [current.caption || fallback, note].filter(Boolean).join('\n');
  $('description').scrollTop = 0;
  $('infoText').textContent = $('description').textContent;
  rulerReadout();
  $('colorLabel').textContent = passName(current);
  for (const b of $('pass').children) {
    b.disabled = b.dataset.pass === 'clay' && !current.clay;
    pressed(b,b.dataset.pass === pass);
  }
  const alt = current.compare && !surface ? labelOf(current) : '同机位白模与材质';
  for (const b of $('mode').children) {
    const value = b.dataset.mode;
    pressed(b,value === mode);
    b.disabled = (value === 'pair' && !hasPair(current)) || (value === 'slide' && !canSlide(current));
    if (value === 'pair') b.title = b.disabled ? '本图没有对照版本' : '并排对照 · ' + alt + ' (P)';
    if (value === 'slide') b.title = b.disabled ? '本图没有可对齐的对照图' : '拖动分界线 · ' + alt + ' (S)';
  }
  $('play').hidden = !canOrbit();
  $('stepcount').hidden = canOrbit();
  $('stepcount').textContent = count + ' / ' + pad(group.length);
  $('prev').disabled = $('next').disabled = group.length < 2;
  const summary = current.title + ' · ' + (surface ? '材质与白模' : pass === 'clay' ? '白模' : passName(current)) +
    (mode === 'single' ? '' : mode === 'pair' ? ' · 并排对照' : ' · 滑动对照');
  stage.setAttribute('aria-label', summary);
  document.title = '惠惠 · 标准身体　E02 N01 · 完整身体验收　/　' + summary;
  reveal();
}
function linkSources(items, imgs) {
  const lines = [], links = $('links');
  links.replaceChildren();
  items.forEach((item,i) => {
    const img = imgs[i], size = img.naturalWidth + ' × ' + img.naturalHeight;
    lines.push(item.label + '　' + size + ' px');
    if (item.main) $('size').textContent = size + ' px';
    const ext = item.url.split('.').at(-1).toUpperCase();
    const short = items.length === 1 ? '原图' : !useReference() ?
      (item.url === current.clay ? '白模' : passName(current)) :
      item.main ? (current.mainTitle && !current.mainTitle.startsWith('E02') ? '主图' : 'E02') : refShort(current);
    const a = node('a', '', short + ' ' + ext);
    a.href = item.url; a.target = '_blank'; a.rel = 'noopener';
    a.title = item.label + ' · ' + current.title + ' · ' + size + ' px';
    a.setAttribute('aria-label', '查看原图 ' + a.title);
    a.append(icon('raw')); links.append(a);
  });
  $('sources').textContent = lines.join('\n');
}
async function show(s, options = {}) {
  if (!options.auto) pause();
  const changedGroup = current?.group !== s.group;
  const reset = changedGroup && !options.registered || options.reset;
  const switched = s !== current;
  const keepAngle = options.registered || !reset && horizontal(s) && horizontal(current);
  if (reset || (switched && !keepAngle)) { view = fitView(); cut = .5; }
  const versionChanged = switched && !!current?.compare !== !!s.compare;
  const desired = options.mode ?? (reset || versionChanged ? defaultMode(s) : mode);
  current = s;
  alternate = !!(hasAlternate(s) && (options.alternate ?? (!reset && alternate)));
  surface = !!(s.compare && s.clay && desired !== 'single' &&
               (options.surface ?? (!reset && surface)));
  mode = !hasPair(s) ? 'single' : desired === 'slide' && !canSlide(s) ? 'pair' : desired;
  pass = (options.pass ?? (reset ? 'color' : pass)) === 'clay' && s.clay ? 'clay' : 'color';
  ruler = !!(calibrated(s) && (options.ruler ?? (!reset && ruler)));
  joints=!!(hasJoints(s) && (options.joints ?? (!reset && joints)));
  $('joints').hidden=!hasJoints(s);pressed($('joints'),joints);
  if (changedGroup) directory();
  const token = ++sequence;
  clearTimeout(waitNotice); clearTimeout(prefetch); clearTimeout(timer);
  loading.hidden = true; error.hidden = true;
  stage.setAttribute('aria-busy','true');
  waitNotice = setTimeout(() => {loading.hidden = false}, 180);
  $('links').replaceChildren(); $('size').textContent = ''; $('sources').textContent = '';
  caption();
  saveHash();
  const items = sources(s,pass,mode);
  try {
    const imgs = await Promise.all(items.map(item => request(item.url)));
    if (token !== sequence) return;
    const primary = imgs.at(-1), ref = imgs[0];
    if (imgs.length === 2 && ref === primary) throw new Error('两张对照图使用相同文件，请检查视图清单。');
    if (imgs.length === 2 && ref.naturalWidth*primary.naturalHeight !== primary.naturalWidth*ref.naturalHeight) {
      if (!useReference()) throw new Error('主图与白模画幅比例不同，请核对机位。');
      // A slider is meaningful only when the two cameras have matching framing.
      unaligned[altIndex(s)].add(s);
      if (mode === 'slide') mode = 'pair';
      caption(); saveHash();
    }
    divider = null;
    panes = mode === 'pair' ? items.map((item,i) => buildPane([item],[imgs[i]])) : [buildPane(items,imgs)];
    panels.replaceChildren(...panes.map(p => p.frame));
    stage.classList.toggle('ring', atOrbit());
    stage.classList.toggle('wipe', mode === 'slide');
    linkSources(items, imgs);
    layout();
    prefetch = setTimeout(warm, 120);
    queueSpin();
  } catch (reason) {
    if (token !== sequence) return;
    pause(); panes = []; divider = null;
    panels.replaceChildren(); $('links').replaceChildren(); $('size').textContent = '';
    $('why').textContent = reason.message;
    $('mainOnly').hidden = mode === 'single' && pass === 'color';
    error.hidden = false;
  } finally {
    if (token === sequence) {
      clearTimeout(waitNotice); loading.hidden = true;
      stage.setAttribute('aria-busy','false');
    }
  }
}

// The comparison shares one image-space center. A lower-resolution reference
// receives the same on-screen dimensions, without stretching a different crop.
const primarySheet = () => panes.at(-1)?.sheets.at(-1);
function geometry(sheet, v = view) {
  const rect = sheet.pane.box.getBoundingClientRect();
  const W = Math.max(1,rect.width), H = Math.max(1,rect.height);
  const ref = primarySheet();
  const registered = !sheet.item.main && (!useReference() || !mismatched(current)) &&
      ref.w * sheet.h === ref.h * sheet.w;
  const native = registered ? ref.w / sheet.w : 1;
  const fit = Math.min(W / sheet.w, H / sheet.h, native);
  const scale = v.kind === 'native' ? native : fit * v.factor;
  const width = sheet.w * scale, height = sheet.h * scale;
  const left = W/2 - v.u * width, top = H/2 - v.v * height;
  return {W,H,rect,fit,scale,width,height,left,top};
}
function layout() {
  if (!panes.length) return;
  const main = primarySheet();
  panels.classList.toggle('stack', mode === 'pair' && main.w / main.h > .8);
  const all = panes.flatMap(p => p.sheets);
  const rendered = all.map(s => geometry(s));
  const g = rendered.at(-1);
  all.forEach(({img,pane},i) => {
    const {left,top,scale} = rendered[i];
    const x = g.scale === 1 ? Math.round(left) : left;
    const y = g.scale === 1 ? Math.round(top) : top;
    img.style.transform = 'translate(' + x + 'px,' + y + 'px) scale(' + scale + ')';
    if(pane.rig&&pane.sheets.at(-1).img===img){
      const {el,svg}=pane.rig;el.hidden=!joints;
      Object.assign(svg.style,{left:x+'px',top:y+'px',width:rendered[i].width+'px',height:rendered[i].height+'px'});
    }
    if (pane.sheets.at(-1).img === img) placeGuide(pane.guide,{...rendered[i],top:y});
  });
  if (divider) {
    const [a,b] = extent(g);
    divider.parentElement.style.setProperty('--cut', (a + (b-a) * cut) + 'px');
    divider.setAttribute('aria-valuenow',String(Math.round(cut * 100)));
  }
  const zoomed = view.kind !== 'fit';
  stage.classList.toggle('zoomed', zoomed);
  $('percent').textContent = Math.round(g.scale * 100) + '%';
  $('percent').title = '主图显示比例 ' + (g.scale * 100).toFixed(1) + '%';
  pressed($('fit'), !zoomed);
  pressed($('actual'), view.kind === 'native');
  $('less').disabled = g.scale <= g.fit + .00001;
  $('more').disabled = g.scale >= 6;
  $('tip').textContent = zoomed ? '拖动平移 · 双击还原' : mode === 'slide' ? '拖动分界线对照' :
    atOrbit() ? '水平拖动环视' : '滚轮缩放 · 双击放大';
}
function extent(g) {
  return [Math.max(0,g.left), Math.min(g.W,g.left + g.width)];
}
function setCut(amount) { cut = clamp(amount); layout(); }
let lastMove = -Infinity;
function beginDivider(e) {
  if (e.button !== 0 || !e.isPrimary || e.pointerType !== 'mouse') return;
  // Keep the handle as the mouse-capture target. Touch continues through the two-finger handler.
  e.preventDefault();e.stopPropagation();pause();
  const handle = e.currentTarget, pid = e.pointerId, g = geometry(primarySheet());
  handle.focus({preventScroll:true});
  const start = e.clientX;
  const move = ev => {
    if (ev.pointerId !== pid || handle !== divider) return;
    if (Math.abs(ev.clientX-start) >= 2) {
      lastMove = performance.now();cutAt(ev.clientX,g);
    }
  };
  const end = ev => {
    if (ev.type!=='blur' && ev.pointerId !== pid) return;
    if (ev.type === 'pointerup') move(ev);
    window.removeEventListener('pointermove',move,true);
    for (const type of ['pointerup','pointercancel','blur']) window.removeEventListener(type,end,true);
  };
  window.addEventListener('pointermove',move,true);
  for (const type of ['pointerup','pointercancel','blur']) window.addEventListener(type,end,true);
  handle.setPointerCapture(pid);
}
function cutAt(x, g) {
  const [a,b] = extent(g);
  setCut((x - g.rect.left - a) / Math.max(1,b-a));
}
function fit() { view = fitView(); layout(); }
function center(u,v) {
  view.u = clamp(u); view.v = clamp(v); layout();
}
function zoomFrom(start, g, factor, anchor, destination = anchor) {
  const main = geometry(primarySheet(),start);
  const next = clamp(factor * g.scale, g.fit, 6*g.fit/main.fit);
  if (next <= g.fit + .00001) {fit(); return}
  const cx = g.rect.left + g.W/2, cy = g.rect.top + g.H/2;
  const dx = clamp(anchor.x-cx, -g.width*start.u, g.width*(1-start.u));
  const dy = clamp(anchor.y-cy, -g.height*start.v, g.height*(1-start.v));
  const k = g.scale/next;
  view = {kind:'relative',factor:next/g.fit};
  center(start.u + (dx * (1-k) + (anchor.x-destination.x)*k) / g.width,
         start.v + (dy * (1-k) + (anchor.y-destination.y)*k) / g.height);
}
function zoomBy(factor, sheet = primarySheet(), point) {
  if (!sheet) return;
  const g = geometry(sheet);
  const anchor = point || {x:g.rect.left+g.W/2, y:g.rect.top+g.H/2};
  zoomFrom({...view}, g, factor, anchor);
}
function pick(sheet, p) {
  if (view.kind !== 'fit') {fit();return}
  const g = geometry(sheet);
  view = {kind:'relative',factor:Math.max(1/geometry(primarySheet()).fit,2)};
  center((p.x-g.rect.left-g.left)/g.width,(p.y-g.rect.top-g.top)/g.height);
}

function step(dir) {
  const list = activeGroup().filter(s => pass!=='clay' && !surface || s.clay);
  show(withOffset(list, list.indexOf(current), dir));
}
function targetLayer() {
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
function spinButton() {
  $('play').querySelector('use').setAttribute('href', playing ? '#i-pause' : '#i-play');
  $('play').querySelector('span').textContent = playing ? '暂停环视' : '自动环视';
  $('play').title = playing ? '暂停环视 (A)' : '自动播放多角度预渲染环视 (A)';
  $('play').setAttribute('aria-label', $('play').title);
  pressed($('play'), playing);
}
function pause() {
  playing = false;
  clearTimeout(timer);
  spinButton();
}
function queueSpin() {
  clearTimeout(timer);
  if (!playing || !canOrbit()) return;
  timer = setTimeout(() => {
    if (!playing || document.hidden) return;
    const ring = orbit(), i = ring.indexOf(current);
    show(withOffset(ring,i,1), {auto:true});
  }, 760);
}
function toggleSpin() {
  if (playing || !canOrbit()) {pause();return}
  playing = true;
  spinButton();
  if (!atOrbit()) show(orbit().find(s => !s.angle) || orbit()[0], {auto:true});
  else queueSpin();
}
const point = e => ({x:e.clientX,y:e.clientY});
const distance = (a,b) => Math.hypot(a.x-b.x,a.y-b.y);
const sheetAt = el => panes.find(p => p.box.contains(el))?.sheets.at(-1);
const points = new Map();
let drag = null;
function touchPair() {
  const [a,b] = points.values();
  return {x:(a.x+b.x)/2,y:(a.y+b.y)/2,span:Math.max(1,distance(a,b))};
}
stage.addEventListener('pointerdown',e => {
  const sheet = sheetAt(e.target);
  if (!sheet || e.button !== 0 || points.size >= 2) return;
  pause();
  const start = point(e), g = geometry(sheet);
  stage.setPointerCapture(e.pointerId);
  points.set(e.pointerId,start);
  if (points.size === 2) {
    const first = drag.sheet;
    drag = {kind:'pinch',pair:touchPair(),sheet:first,g:geometry(first),initial:{...view}};
    return;
  }
  let kind = 'idle';
  if (divider?.contains(e.target)) {
    kind = 'cut';
  } else if (atOrbit() && e.shiftKey) kind = 'ring';
  else if (view.kind !== 'fit') kind = 'pan';
  else if (divider) kind = 'cut';
  else if (atOrbit()) kind = 'ring';
  drag = {kind,start,sheet,g,initial:{...view},ring:orbit(),from:orbit().indexOf(current)};
});
stage.addEventListener('pointermove', e => {
  if (!drag || !points.has(e.pointerId)) return;
  const p = point(e);
  points.set(e.pointerId,p);
  const {kind,start,g,initial} = drag;
  if (kind === 'pinch') {
    if (points.size !== 2) return;
    const t = touchPair();
    zoomFrom(initial, g, t.span/drag.pair.span, drag.pair, t);
    return;
  }
  if (kind === 'idle' || distance(p,start)<2 && !drag.moved) return;
  drag.moved = true;
  if (kind === 'cut') cutAt(p.x,g);
  if (kind === 'pan') {
    stage.classList.add('moving');
    center(initial.u - (p.x-start.x)/g.width, initial.v - (p.y-start.y)/g.height);
  }
  if (kind === 'ring') {
    const spacing = clamp(g.W / (drag.ring.length * .95), 26, 82);
    const s = withOffset(drag.ring,drag.from,Math.round((p.x-start.x)/spacing));
    if (s !== current) show(s);
  }
});
for (const type of ['pointerup','pointercancel','lostpointercapture']) {
  stage.addEventListener(type,e => {
    if (!points.delete(e.pointerId)) return;
    if (type === 'pointerup' && drag?.kind === 'cut' && (drag.moved || Math.abs(e.clientX-drag.start.x)>=2)) {lastMove=performance.now();cutAt(e.clientX,drag.g);}
    stage.classList.remove('moving');
    drag = points.size && drag ? {kind:'idle',sheet:drag.sheet} : null;
  });
}
stage.addEventListener('dblclick',e => {
  if (performance.now()-lastMove<300) return;
  // With pointer capture the browser may dispatch dblclick on the stable stage.
  const target = document.elementFromPoint(e.clientX,e.clientY);
  if (divider?.contains(target)) {setCut(.5);return}
  const sheet = sheetAt(target);
  if (sheet) {pause();pick(sheet, point(e))}
});
stage.addEventListener('wheel',e => {
  const sheet = sheetAt(e.target);
  if (!sheet || !e.deltaY) return;
  e.preventDefault();
  pause();
  const delta = clamp(e.deltaY*(e.deltaMode ? 18 : 1),-180,180);
  zoomBy(Math.exp(-delta*(e.ctrlKey ? .012 : .0028)),sheet,point(e));
},{passive:false});

function expanded(on) {
  focus = on;
  app.classList.toggle('focus', on);
  const title = on ? '退出全屏' : '全屏查看';
  $('expand').title = title + ' (F)';
  $('expand').setAttribute('aria-label',title);
  $('expand').querySelector('use').setAttribute('href',on ? '#i-shrink' : '#i-full');
  pressed($('expand'),on); menu(); layout();
}
async function fullscreen() {
  if (document.fullscreenElement) {
    try { await document.exitFullscreen() } catch { expanded(false) }
  } else if (focus) expanded(false);
  else {
    expanded(true);
    if (app.requestFullscreen) try { await app.requestFullscreen() } catch {}
  }
}
function chooseMode(m) {
  if (m !== 'single' && !hasPair(current) || m === 'slide' && !canSlide(current)) return;
  show(current,{mode:m});
}
function reset() {show(current,{reset:true,pass:'color'})}
function initial() {menu();show(home,{mode:'pair',pass:'color',reset:true})}
function showDialog(id) {
  pause(); $(id).showModal();
}
for (const dialog of document.querySelectorAll('dialog')) {
  dialog.querySelector('.dismiss').onclick = () => dialog.close();
  dialog.onclick = e => {
    if (e.target !== dialog) return;
    const r = dialog.getBoundingClientRect();
    if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom) dialog.close();
  };
}
for (const b of $('pass').children) b.onclick = () => show(current,{pass:b.dataset.pass});
for (const b of $('mode').children) b.onclick = () => chooseMode(b.dataset.mode);
$('retry').onclick = () => show(current);
$('mainOnly').onclick = () => show(current,{mode:'single',pass:'color'});
$('baseline').onclick = () => compareVersion(false);
$('alternate').onclick = () => compareVersion(true);
$('home').onclick = initial;
$('reference').onclick = changeReference;
$('ruler').onclick = toggleRuler;
$('joints').onclick=switchJoints;
$('prev').onclick = () => step(-1);
$('next').onclick = () => step(1);
$('play').onclick = toggleSpin;
$('fit').onclick = fit;
$('actual').onclick = () => {view.kind = 'native'; layout()};
$('more').onclick = () => zoomBy(1.35);
$('less').onclick = () => zoomBy(1/1.35);
$('reset').onclick = reset;
$('expand').onclick = fullscreen;
$('helpBtn').onclick = () => showDialog('help');
$('noteBtn').onclick = $('infoBtn').onclick = () => showDialog('information');
document.addEventListener('fullscreenchange', () => expanded(!!document.fullscreenElement));
document.addEventListener('visibilitychange', () => { if (document.hidden) pause() });
window.addEventListener('hashchange', readHash);
window.addEventListener('keydown',e => {
  if (e.metaKey || e.ctrlKey || e.altKey || e.isComposing || e.defaultPrevented ||
      e.target === $('jump') || $('help').open || $('information').open) return;
  const k = e.key.toLowerCase();
  if (k === 'escape') {
    if (drawer) menu();
    else if (focus) fullscreen();
    else if (playing) pause();
    else fit();
  } else if (k === 'arrowleft' || k === 'arrowright') {
    step(k === 'arrowleft' ? -1 : 1);
    if (rail.contains(e.target)) buttons.get(current).focus({preventScroll:true});
  } else if (k === 'home') initial();
  else if (k === '0') fit();
  else if (k === '1') $('actual').click();
  else if (k === '+' || k === '=') zoomBy(1.35);
  else if (k === '-' || k === '_') zoomBy(1/1.35);
  else if (e.repeat) return;
  else if (k === 'b') changeReference();
  else if (k === 'v' && hasAlternate(current)) compareVersion(!alternate);
  else if (k === 'h') toggleRuler();
  else if (k === 'j') switchJoints();
  else if (k === 'i') showDialog('information');
  else if (k === 't') $('railToggle').click();
  else if (k === 'q' && targetLayer()) switchLayer();
  else if (k === 'm' && current.clay) show(current,{pass:pass === 'clay' ? 'color' : 'clay'});
  else if (k === 'a') toggleSpin();
  else if (k === 'p') chooseMode('pair');
  else if (k === 's') chooseMode('slide');
  else if (k === 'd') chooseMode('single');
  else if (k === 'r') reset();
  else if (k === 'f') fullscreen();
  else if (k === '?' || k === '/') showDialog('help');
  else return;
  e.preventDefault();
});
new ResizeObserver(() => {layout();reveal()}).observe(stage);
menu();
readHash();
})();
