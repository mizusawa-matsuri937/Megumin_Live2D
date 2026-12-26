// Classic scripts keep this page usable on file://, without a local web server.
(() => {
'use strict';

const labels = {
  full: '全身环视', half: '半身', head: '头肩与颈部', detail: '身体细节',
  compare: '原画与定稿', analysis: '检查记录'
};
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
const source = Array.isArray(window.GALLERY) ? window.GALLERY : [];
const shots = source.filter(s => s && s.src && s.id != null && Object.hasOwn(labels, s.group))
  .map(s => ({...s, id:String(s.id), title:s.title || String(s.id)}));
if (!shots.length) {
  error.firstElementChild.textContent = '未找到机位清单。请确认 records/gallery.js 与验收页面一起保存。';
  error.hidden = false;
  $('retry').onclick = () => location.reload();
  return;
}

const groups = new Map(), rings = new Map(), byId = new Map(), arcs = new Set();
for (const name of Object.keys(labels)) {
  const list = shots.filter(s => s.group === name);
  if (!list.length) continue;
  groups.set(name, list);
  // Rotate from front towards the character's right. Elevated views stay out of the orbit.
  const ring = list.filter(s => s.spin && Number.isFinite(s.angle));
  const angles = ring.map(s => s.angle);
  // A partial head sequence should reverse at the side instead of jumping 180°.
  if (ring.length > 1 && Math.max(...angles) - Math.min(...angles) <= 180) {
    arcs.add(name);
    ring.sort((a,b) => b.angle - a.angle);
  } else ring.sort((a,b) => ((360 - a.angle) % 360) - ((360 - b.angle) % 360));
  rings.set(name, ring);
  for (const s of list) byId.set(s.id, s);
}
const neckPair = byId.get('rearL');
const screenshotPair = byId.get('l120');
const detailPair = byId.get('collar120');
$('neckCheck').hidden = !neckPair;
$('spotCheck').hidden = !screenshotPair;
$('detailHelp').hidden = !detailPair;
$('clearHelp').hidden = !byId.has('clearL') && !byId.has('clearR');
const home = rings.get('full')?.find(s => s.angle === 0) || groups.get('full')?.[0] || shots[0];
const validModes = ['single','pair','slide'];
const hasPair = s => !!(s.before || s.clay);
const canSlide = s => hasPair(s) && (!s.before || s.aligned !== false);
const defaultMode = s => s.before && s.group === 'compare' ? 'pair' : 'single';
const withOffset = (list, from, offset) => list[((from + offset) % list.length + list.length) % list.length];
const angleGap = (a, b) => Math.abs(((a - b + 540) % 360) - 180);
function angleName(s) {
  const parts = [];
  if (Number.isFinite(s.angle)) {
    const v = Math.abs(s.angle);
    if (v === 0 || v === 180) parts.push(v ? '背向 180°' : '正向 0°');
    else parts.push('角色' + (s.angle < 0 ? '右' : '左') + (v === 90 ? '侧' : v < 90 ? '前' : '后') + ' ' + v + '°');
  }
  if (s.elevation) parts.push((s.elevation > 0 ? '俯 ' : '仰 ') + Math.abs(s.elevation) + '°');
  return parts.join(' · ');
}
let current, pass, mode, playing = false, playDirection = 1, sequence = 0;
let surface = false;
let timer, waitNotice, prefetch, panes = [], divider = null;
let folded = false, focus = false, drawer = false;
const buttons = new Map(), groupButtons = new Map();
const activeGroup = () => groups.get(current.group);
const orbit = () => rings.get(current.group);
const canOrbit = () => orbit().length > 1;
const atOrbit = () => canOrbit() && orbit().includes(current);
function orbitOffset(ring, from, offset) {
  return arcs.has(current.group) ? ring[clamp(from+offset,0,ring.length-1)] : withOffset(ring,from,offset);
}
const fitView = () => ({kind:'fit', factor:1, u:.5, v:.5});
let view = fitView(), cut = .5;

function saveHash() {
  const hash = '#' + encodeURIComponent(current.id) + (mode === defaultMode(current) ? '' : '/' + mode) +
    (view.kind === 'spot' ? '/spot' : '') + (surface ? '/surface' : '') +
    (pass === 'clay' ? '/clay' : '');
  if (hash === location.hash) return;
  try { history.replaceState(null, '', hash); } catch { location.hash = hash; }
}
function readHash() {
  const [id, ...flags] = location.hash.slice(1).split('/');
  let s, alias;
  try {
    const key = decodeURIComponent(id);
    s = byId.get(key);
    if (!s && key.startsWith('a02_')) {
      alias = true;
      s = byId.get(key.slice(4));
    }
  } catch {}
  s ||= home;
  const m = flags.find(f => validModes.includes(f)) || (alias ? 'pair' : defaultMode(s));
  const p = flags.includes('clay') ? 'clay' : 'color';
  const isSpot = flags.includes('spot') && !!s.spot;
  const isSurface = flags.includes('surface') && !!s.versionPair && m !== 'single';
  if (current === s && mode === m && pass === p && isSurface === surface &&
      isSpot === (view.kind === 'spot')) return;
  show(s, {mode:m, pass:p, reset:true, spot:isSpot, surface:isSurface});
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
  let s = groups.get(name)[0];
  if (name === 'full' || name === 'half') {
    const ring = rings.get(name);
    const direction = atOrbit() ? current.angle : 0;
    if (ring.length) s = ring.reduce((a,b) => angleGap(a.angle, direction) <= angleGap(b.angle, direction) ? a : b);
  }
  show(s, {reset:true});
  menu();
}
for (const [name, list] of groups) {
  const b = node('button', '', labels[name]);
  b.dataset.group = name;
  b.title = labels[name] + ' · ' + list.length + ' 个视图';
  b.onclick = () => selectGroup(name);
  $('groups').append(b);
  groupButtons.set(name,b);
  const opt = node('option','', labels[name]);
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
    img.dataset.source = s.thumb || s.src;
    if (!s.thumb) img.dataset.large = '1';
    img.onerror = () => {
      if (!img.hasAttribute('src')) return;
      if (img.dataset.large) {img.hidden = true;return}
      img.dataset.large = '1'; img.dataset.source = s.src; img.src = s.src;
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
function sources(s, p, m) {
  const white = p === 'clay' && s.clay;
  const title = s.group === 'analysis' ?
    (s.mainTitle || 'A03 · 检查记录') + (white ? '白模' : '') :
    (white ? 'A03 · 白模' : 'A03 · 材质');
  const result = [{url:white || s.src, label:title, main:true}];
  if (m !== 'single' && hasPair(s)) {
    if (s.before && !(surface && s.versionPair)) {
      const oldClay = white && s.beforeClay;
      result.unshift({
        url:oldClay || s.before,
        label:oldClay ? s.beforeClayTitle : (s.beforeTitle || '参照图')
      });
    } else result.unshift({url:white ? s.src : s.clay, label:white ? 'A03 · 材质' : 'A03 · 白模'});
  }
  return result;
}
function warm() {
  if (document.hidden || !error.hidden) return;
  const list = atOrbit() ? orbit() : activeGroup(), i = list.indexOf(current);
  const urls = new Set();
  for (const offset of [1,-1]) {
    const s = atOrbit() ? orbitOffset(list,i,offset) : withOffset(list,i,offset);
    for (const item of sources(s,pass,mode)) urls.add(item.url);
  }
  for (const url of urls) request(url, 'low').catch(() => {});
}

function plane(pane, img, item, overlay) {
  const layer = node('div', 'layer' + (overlay ? ' comparison' : ''));
  img.alt = item.label + ' · ' + current.title;
  layer.append(img);
  pane.box.append(layer);
  const sheet = {img, w:img.naturalWidth, h:img.naturalHeight, pane, item};
  pane.sheets.push(sheet);
  return sheet;
}
function buildPane(items, imgs) {
  const pane = {box:node('figure','pane'), sheets:[]};
  items.forEach((item,i) => plane(pane, imgs[i], item, i > 0));
  if (mode !== 'single') {
    for (const item of items) pane.box.append(node('figcaption', 'badge' + (item.main ? ' current' : ''), item.label));
  }
  if (items.length > 1) {
    divider = node('div','divider');
    divider.tabIndex = 0;
    divider.setAttribute('role','slider');
    divider.setAttribute('aria-label','分界线，左为' + items[0].label + '，右为' + items[1].label);
    divider.setAttribute('aria-valuemin','0'); divider.setAttribute('aria-valuemax','100');
    divider.append(icon('slide'));
    divider.onkeydown = e => {
      const positions = {ArrowLeft:cut-.02, ArrowRight:cut+.02, Home:0, End:1, Enter:.5};
      if (!Object.hasOwn(positions,e.key)) return;
      e.preventDefault(); e.stopPropagation(); setCut(positions[e.key]);
    };
    pane.box.append(divider);
  }
  return pane;
}
function clearShot() {
  const right = current.angle < 0;
  return byId.get(right ? 'clearR' : 'clearL') || byId.get('clearL') || byId.get('clearR');
}
function inspect(s) {
  if (!s) return;
  menu();
  show(s, {mode:s.before ? 'pair' : 'single', pass:'color', reset:true, spot:!!s.spot});
}
function openClear() {
  const diagnostic = clearShot();
  if (!diagnostic) return;
  menu();
  show(diagnostic, {mode:'single', pass:'color', reset:true});
}
function changeReference() {
  if (!current.versionPair || !current.clay) return;
  show(current, {mode:mode === 'single' ? 'pair' : mode, surface:!surface});
}
function caption() {
  const group = activeGroup(), i = group.indexOf(current), count = pad(i+1);
  const name = labels[current.group], angle = angleName(current);
  for (const [s,b] of buttons) pressed(b, current === s);
  reveal();
  const diagnostic = clearShot();
  $('detailCheck').hidden = !detailPair ||
    !['l120','neckL','rearL','clearL','clearR','napeL'].includes(current.id);
  $('clearCheck').hidden = !diagnostic || !(current.group === 'head' ||
    current.group === 'half' || current.id === 'l120' || current === detailPair);
  if (diagnostic) $('clearCheck').title = diagnostic.title + ' (V)';
  $('swapRef').hidden = mode === 'single' || !current.versionPair || !current.clay;
  $('swapRef').title = surface ? '改回 A02 与 A03 的同机位对照 (B)' : '改用 A03 的材质与白模对照 (B)';
  $('swapRef').textContent = surface ? '新旧对照' : '同版白模';
  $('swapRef').setAttribute('aria-label', $('swapRef').title);
  $('index').textContent = count;
  $('groupName').textContent = name + (current.frame ? ' · 帧 ' + current.frame : '');
  $('angle').textContent = angle;
  $('shot').title = $('shot').textContent = current.title;
  $('infoTitle').textContent = 'A03 · ' + current.title;
  const fallback = current.versionPair ?
    (atOrbit() ? '水平拖动切换预渲染角度。' : '滚轮缩放，拖动查看局部。') +
    '选择并排或滑动，可比较 A02 和 A03。' :
    current.before && current.aligned === false ? '两图的构图或姿势不同，各自适应窗口。' :
    atOrbit() ? '多角度预渲染环视。水平拖动切换方向，滚轮放大后可拖动查看局部。' :
    '滚轮缩放，拖动查看局部，双击放大或还原。';
  $('description').textContent = surface ? '两张均为 A03。对照材质与白模的起伏，按 B 返回 A02 和 A03 同机位比较。' : current.desc || fallback;
  $('infoText').textContent = [name,angle].filter(Boolean).join(' · ') + '　' + $('description').textContent;
  $('colorLabel').textContent = current.group === 'analysis' && !current.clay ? (current.diagnostic ? '检查渲染' : '检查图') : '材质';
  for (const b of $('pass').children) {
    b.disabled = b.dataset.pass === 'clay' && !current.clay;
    pressed(b,b.dataset.pass === pass);
  }
  const alt = surface ? '同机位白模与材质' : (pass === 'clay' && current.beforeClayTitle) || current.beforeTitle || (current.before ? '参照图' : '同机位白模与材质');
  for (const b of $('mode').children) {
    const value = b.dataset.mode;
    pressed(b,value === mode);
    b.disabled = (value === 'pair' && !hasPair(current)) || (value === 'slide' && !canSlide(current));
    if (value === 'pair') b.title = b.disabled ? '此图没有对照版本' : '并排对照 · ' + alt + ' (P)';
    if (value === 'slide') b.title = b.disabled ? '此机位未提供可对齐的对照图' : '拖动分界线 · ' + alt + ' (S)';
  }
  $('play').hidden = !canOrbit();
  $('stepcount').hidden = canOrbit();
  $('stepcount').textContent = count + ' / ' + pad(group.length);
  $('prev').disabled = $('next').disabled = group.length < 2;
  const summary = current.title + ' · ' + (surface ? '材质与白模' : pass === 'clay' ? '白模' : $('colorLabel').textContent) +
    (mode === 'single' ? '' : mode === 'pair' ? ' · 并排对照' : ' · 滑动对照');
  stage.setAttribute('aria-label', summary);
  document.title = '惠惠 · 红魔校服　A03 · ' + summary;
}
function linkSources(items, imgs) {
  const lines = [], links = $('links');
  links.replaceChildren();
  items.forEach((item,i) => {
    const img = imgs[i], size = img.naturalWidth + ' × ' + img.naturalHeight;
    lines.push(item.label + '　' + size + ' px');
    if (item.main) $('size').textContent = size + ' px';
    const ext = item.url.split('.').at(-1).toUpperCase();
    const key = item.label.split(' · ')[0];
    const short = items.length === 1 ? '原图' : surface ? (item.label.includes('白模') ? '白模' : '材质') :
      item.main ? 'A03' : ['A02','D02','C26B'].includes(key) ? key : '对照';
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
  const old = current;
  current = s;
  if (changedGroup || options.reset || (s !== old && view.box)) {view = fitView(); cut = .5}
  if (options.spot && s.spot) view = {kind:'spot', u:s.spot.u, v:s.spot.v, box:s.spot};
  const desired = options.mode ?? (changedGroup || options.reset || (s.group === 'compare' && s !== old && mode === 'single') ? defaultMode(s) : mode);
  mode = !hasPair(s) ? 'single' : desired === 'slide' && !canSlide(s) ? 'pair' : desired;
  surface = !!(s.versionPair && s.clay && mode !== 'single' &&
               (options.surface ?? (!changedGroup && !options.reset && surface)));
  pass = (options.pass ?? (options.reset ? 'color' : pass)) === 'clay' && s.clay ? 'clay' : 'color';
  if (changedGroup) directory();
  const token = ++sequence;
  clearTimeout(waitNotice); clearTimeout(prefetch); clearTimeout(timer);
  loading.hidden = true; error.hidden = true;
  stage.setAttribute('aria-busy','true');
  waitNotice = setTimeout(() => {loading.hidden = false}, 180);
  caption();
  saveHash();
  const items = sources(s,pass,mode);
  try {
    const imgs = await Promise.all(items.map(item => request(item.url)));
    if (token !== sequence) return;
    if (imgs.length === 2 && imgs[0] === imgs[1]) throw new Error('对照图与当前图使用相同文件');
    const primary = imgs.at(-1);
    if ((s.w && Number(s.w) !== primary.naturalWidth) || (s.h && Number(s.h) !== primary.naturalHeight)) {
      throw new Error('图幅与机位清单不符 · ' + items.at(-1).url);
    }
    divider = null;
    panes = mode === 'pair' ? items.map((item,i) => buildPane([item],[imgs[i]])) : [buildPane(items,imgs)];
    panels.replaceChildren(...panes.map(p => p.box));
    stage.classList.toggle('ring', atOrbit());
    stage.classList.toggle('wipe', mode === 'slide');
    linkSources(items, imgs);
    layout();
    prefetch = setTimeout(warm, 110);
    queueSpin();
  } catch (reason) {
    if (token !== sequence) return;
    pause(); panes = []; divider = null;
    panels.replaceChildren(); $('links').replaceChildren(); $('size').textContent = '';
    error.firstElementChild.textContent = reason.message;
    error.hidden = false;
  } finally {
    if (token === sequence) {
      clearTimeout(waitNotice); loading.hidden = true;
      stage.setAttribute('aria-busy','false');
    }
  }
}

// Each image fits its own pane. Matching cameras share a normalized center and zoom.
const primarySheet = () => panes.at(-1)?.sheets.at(-1);
function geometry(sheet, v = view) {
  const rect = sheet.pane.box.getBoundingClientRect();
  const W = Math.max(1,rect.width), H = Math.max(1,rect.height);
  // D02 and C26B use the same framing at lower resolution. In aligned pairs,
  // 100% means one A03 pixel per CSS pixel, with both images covering the same area.
  const ref = primarySheet();
  const registered = !sheet.item.main && current.aligned !== false && ref.w * sheet.h === ref.h * sheet.w;
  const native = registered ? ref.w / sheet.w : 1;
  const fit = Math.min(W / sheet.w, H / sheet.h, native);
  const scale = v.kind === 'native' ? native : v.kind === 'spot' ?
    Math.min(6, W / (sheet.w * v.box.width), H / (sheet.h * v.box.height)) : fit * v.factor;
  const width = sheet.w * scale, height = sheet.h * scale;
  const left = W/2 - v.u * width, top = H/2 - v.v * height;
  return {W,H,rect,fit,scale,width,height,left,top};
}
function layout() {
  if (!panes.length) return;
  const main = primarySheet();
  const aspect = (main.w / main.h) * (view.box ? view.box.width / view.box.height : 1);
  panels.classList.toggle('stack', mode === 'pair' && aspect > .8);
  const all = panes.flatMap(p => p.sheets);
  const rendered = all.map(s => geometry(s));
  const g = rendered.at(-1);
  all.forEach(({img},i) => {
    const {left,top,scale} = rendered[i];
    const x = g.scale === 1 ? Math.round(left) : left;
    const y = g.scale === 1 ? Math.round(top) : top;
    img.style.transform = 'translate(' + x + 'px,' + y + 'px) scale(' + scale + ')';
  });
  if (divider) {
    const [a,b] = extent(g);
    divider.parentElement.style.setProperty('--cut', (a + (b-a) * cut) + 'px');
    divider.setAttribute('aria-valuenow',String(Math.round(cut * 100)));
  }
  const zoomed = view.kind !== 'fit';
  stage.classList.toggle('zoomed', zoomed);
  pressed($('neckCheck'), current === neckPair && view.kind === 'spot');
  pressed($('spotCheck'), current === screenshotPair && view.kind === 'spot');
  $('percent').textContent = Math.round(g.scale * 100) + '%';
  $('percent').title = 'A03 显示比例 ' + (g.scale * 100).toFixed(1) + '%';
  pressed($('fit'), !zoomed);
  pressed($('actual'), view.kind === 'native');
  $('less').disabled = g.scale <= g.fit + .00001;
  $('more').disabled = g.scale >= 6;
  $('tip').textContent = view.kind === 'spot' ? '按 0 看完整画面' : zoomed ? '拖动平移 · 双击还原' : mode === 'slide' ? '拖动分界线对照' :
    atOrbit() ? '多角度预渲染 · 水平拖动环视' : '滚轮缩放 · 双击放大';
}
function extent(g) {
  return [Math.max(0,g.left), Math.min(g.W,g.left + g.width)];
}
function setCut(amount) { cut = clamp(amount); layout(); }
function cutAt(x, g) {
  const [a,b] = extent(g);
  setCut((x - g.rect.left - a) / Math.max(1,b-a));
}
// Named spot views restore the same framing on refresh. A manual adjustment
// should clear the preset in the URL and keep the selected camera and pass.
function changedView() {
  if (view.kind !== 'spot' && location.hash.includes('/spot')) saveHash();
  layout();
}
function fit() { view = fitView(); changedView(); }
function center(u,v) {
  if (view.kind === 'spot') {
    const g = geometry(primarySheet());
    view = {kind:'relative',factor:g.scale / g.fit,box:view.box};
  }
  view.u = clamp(u); view.v = clamp(v); changedView();
}
function zoomFrom(start, g, factor, anchor, destination = anchor) {
  const main = geometry(primarySheet(),start);
  const next = clamp(factor * g.scale, g.fit, 6*g.fit/main.fit);
  if (next <= g.fit + .00001) {fit(); return}
  const cx = g.rect.left + g.W/2, cy = g.rect.top + g.H/2;
  const dx = clamp(anchor.x-cx, -g.width*start.u, g.width*(1-start.u));
  const dy = clamp(anchor.y-cy, -g.height*start.v, g.height*(1-start.v));
  const k = g.scale/next;
  view = {kind:'relative',factor:next/g.fit,box:start.box};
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
  const list = activeGroup();
  show(withOffset(list, list.indexOf(current), dir));
}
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
    if (arcs.has(current.group) && !ring[i+playDirection]) playDirection *= -1;
    show(orbitOffset(ring,i,playDirection), {auto:true});
  }, 760);
}
function toggleSpin() {
  if (playing || !canOrbit()) {pause();return}
  playDirection = 1;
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
    divider.focus({preventScroll:true});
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
    const s = orbitOffset(drag.ring,drag.from,Math.round((p.x-start.x)/spacing));
    if (s !== current) show(s);
  }
});
for (const type of ['pointerup','pointercancel','lostpointercapture']) {
  stage.addEventListener(type,e => {
    if (!points.delete(e.pointerId)) return;
    if (type === 'pointerup' && drag?.kind === 'cut' && drag.moved) cutAt(e.clientX,drag.g);
    stage.classList.remove('moving');
    drag = points.size ? {kind:'idle',sheet:drag.sheet} : null;
  });
}
stage.addEventListener('dblclick',e => {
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
function initial() {menu();show(home,{mode:'single',pass:'color',reset:true})}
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
$('home').onclick = initial;
$('neckCheck').onclick = () => inspect(neckPair);
$('spotCheck').onclick = () => inspect(screenshotPair);
$('detailCheck').onclick = () => inspect(detailPair);
$('swapRef').onclick = changeReference;
$('clearCheck').onclick = openClear;
$('prev').onclick = () => step(-1);
$('next').onclick = () => step(1);
$('play').onclick = toggleSpin;
$('fit').onclick = fit;
$('actual').onclick = () => {view.kind = 'native'; changedView()};
$('more').onclick = () => zoomBy(1.35);
$('less').onclick = () => zoomBy(1/1.35);
$('reset').onclick = reset;
$('expand').onclick = fullscreen;
$('helpBtn').onclick = () => showDialog('help');
$('infoBtn').onclick = () => showDialog('information');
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
  else if (k === 'n') inspect(neckPair);
  else if (k === 'c') inspect(screenshotPair);
  else if (k === 'x') inspect(detailPair);
  else if (k === 'v') openClear();
  else if (k === '0') fit();
  else if (k === '1') $('actual').click();
  else if (k === '+' || k === '=') zoomBy(1.35);
  else if (k === '-' || k === '_') zoomBy(1/1.35);
  else if (e.repeat) return;
  else if (k === 'b') changeReference();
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
