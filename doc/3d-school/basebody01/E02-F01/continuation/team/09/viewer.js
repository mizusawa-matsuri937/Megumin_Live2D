// Classic script with embedded catalogue so the local viewer has no network dependencies.
(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const D = JSON.parse($('data').textContent);
  const stage = $('stage'), images = $('images'), frame = $('frame'), seam = $('seam');
  const narrow = matchMedia('(max-width:940px)');
  const byID = new Map(D.shots.map(s => [s.id,s]));
  const buttons = new Map(), tabs = new Map();
  const modes = ['single','pair','slide'];
  const passes = ['color','clay','wire'];
  const candidateIDs = ['r1match','r1','raw','fit','arc','curve'];
  const selectors = ['A','B'];
  const $all = selector => [...document.querySelectorAll(selector)];
  const clamp = (x,lo=0,hi=1) => Math.min(hi,Math.max(lo,x));
  const count = x => String(x).padStart(2,'0');
  const press = (el,b) => el.setAttribute('aria-pressed',String(!!b));
  const setIcon = (el,k) => el.querySelector('use').setAttribute('href','#i-'+k);
  function el(tag,cls,text) {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text) e.textContent = text;
    return e;
  }
  const group = id => D.shots.filter(s => s.group === id);
  const contains = (s,k) => Object.hasOwn(s.layers,k);
  const other = (s,k) => [s.left,'color','clay'].find(key => key !== k && contains(s,key));
  const alternate = (list,s,n) => list[(list.indexOf(s)+n%list.length+list.length)%list.length];
  let shot, mode, a, b, guide = false, split = .5, playing = false;
  let timer, serial = 0, busy = false, renderTimer, prefetch = [];
  let folded = false, drawer = false, immersive = false;
  const fit = () => ({scale:null,x:.5,y:.5,foot:false});
  let view = fit();
  const size = (k = b) => D.sizes[shot.layers[k].src];
  function stateHash() {
    const fields = [shot.id,mode];
    if (a !== shot.left || b === shot.left) fields.push('a-'+a);
    if (b !== 'color') fields.push('b-'+b);
    if (guide) fields.push('guide');
    if (view.foot) fields.push('foot');
    if (mode === 'slide' && split !== .5) fields.push('p'+Math.round(split*100));
    return '#'+fields.join('/');
  }
  function remember() {
    for (const entry of $all('.r1Gallery'))
      entry.href = '../index.html#'+shot.id+'/single/'+currentPass()+(view.foot?'/foot':'');
    const hash = stateHash();
    if (location.hash !== hash) {
      try { history.replaceState(null,'',hash); }
      catch { location.replace(hash); }
    }
  }
  function route() {
    if (shot && stateHash() === location.hash) return;
    const [id,...options] = location.hash.slice(1).split('/');
    const s = byID.get(id) || D.shots[0];
    let left = s.left, right = 'color', m = s.mode, g = false, cut = .5;
    for (const k of options) {
      if (modes.includes(k)) m = k;
      else if (k === 'guide') g = true;
      else if (/^p\d+$/.test(k)) cut = clamp(Number(k.slice(1))/100);
      else if (k.startsWith('a-')) left = k.slice(2);
      else if (k.startsWith('b-')) right = k.slice(2);
      else if (passes.includes(k)) right = k;
      else if (contains(s,k)) left = k;
    }
    if (m==='single' && options.includes('r1') && !options.some(k=>k.startsWith('b-'))) {
      left = s.left;
      right = D.r1passes[right] || 'r1';
    }
    pause();
    open(s,{left,right,m,g,cut,foot:options.includes('foot')});
  }
  function open(s,{left=s.left,right='color',m=s.mode,g=false,cut=.5,keep=false,foot=false}={}) {
    const fresh = !shot || shot.group !== s.group;
    const oldWidth = shot ? size()[0] : 1;
    shot = s;
    b = contains(s,right) ? right : 'color';
    a = contains(s,left) && left !== b ? left : other(s,b);
    mode = m;
    guide = g && !!D.contours[s.camera];
    split = cut;
    if (!keep) view = fit();
    else if (view.scale !== null) view.scale *= oldWidth/size()[0];
    view.foot = foot && !!D.contours[s.camera];
    if (fresh) buildRail();
    render();
  }
  function advance(n,{orbit=false,manual=true}={}) {
    if (manual) pause();
    const seq = orbit && shot.ring ? D.shots.filter(s => s.ring === shot.ring) : group(shot.group);
    const s = alternate(seq,shot,n);
    const outfit = k => ['bare','shoe','legs','boots'].includes(k);
    const nextKey = k => shot.group==='body' && outfit(k) ? Object.keys(s.layers).find(outfit) : k;
    const keep = s.ring && s.ring === shot.ring;
    open(s,{left:nextKey(a),right:nextKey(b),m:mode,g:guide,cut:split,keep,foot:view.foot});
  }
  function currentPass() {
    return passes.find(k=>b===k || b===D.r1passes[k]) || 'color';
  }
  function priorFor(pass) {
    return pass==='color' && contains(shot,'r1match') ? 'r1match' : D.r1passes[pass];
  }
  function compare(reference=false) {
    if (reference && !contains(shot,'ref')) return;
    pause();
    const right = currentPass();
    const left = reference ? 'ref' : priorFor(right);
    open(shot,{left,right,m:mode==='slide'?'slide':'pair',g:guide,cut:split,keep:true,foot:view.foot});
  }
  function setVersion(side,key,show=true) {
    if (!contains(shot,key)) return;
    pause();
    const oldWidth = size()[0];
    if (side === 'A') {
      if (key === b) b = a;
      a = key;
      if (show && mode === 'single') mode = 'pair';
    } else {
      if (key === a) a = b;
      b = key;
    }
    if (view.scale !== null) view.scale *= oldWidth/size()[0];
    render();
  }
  function switchMode(m) {
    pause();
    mode = m;
    render();
  }
  function toggleGuide() {
    if (!D.contours[shot.camera]) return;
    guide = !guide;
    press($('guide'),guide);
    $all('.contour').forEach(e => e.style.display = guide ? '' : 'none');
    remember();
    hint();
  }
  function showDrawer(value) {
    drawer = narrow.matches && value && !immersive;
    document.body.classList.toggle('drawer',drawer);
    document.body.classList.toggle('folded',!narrow.matches && folded);
    $('veil').hidden = !drawer;
    $('toggle').setAttribute('aria-expanded', String(narrow.matches ? drawer : !folded));
  }
  function toggleRail() {
    if (!narrow.matches) folded = !folded;
    showDrawer(!drawer);
  }
  function focusWithin(nav,el,horizontal=false) {
    const box = nav.getBoundingClientRect(), item = el.getBoundingClientRect();
    if (horizontal && (item.right > box.right || item.left < box.left))
      nav.scrollLeft += item.left-box.left-(box.width-item.width)/2;
    if (!horizontal && (item.bottom > box.bottom || item.top < box.top))
      nav.scrollTop += item.top-box.top-(box.height-item.height)/2;
  }
  for (const [groupID,name] of Object.entries(D.groups)) {
    const tab = el('button','',name);
    tab.dataset.groupId = groupID;
    tab.onclick = () => {
      pause();
      showDrawer(false);
      open(group(groupID)[0]);
    };
    tabs.set(groupID,tab);
    $('groups').append(tab);
  }
  function buildRail() {
    const rail = $('rail');
    rail.replaceChildren();
    buttons.clear();
    document.body.dataset.group = shot.group;
    $('category').textContent = D.groups[shot.group];
    for (const [k,tab] of tabs) press(tab,k === shot.group);
    focusWithin($('groups'),tabs.get(shot.group),true);
    for (const s of group(shot.group)) {
      const thumb = el('button','thumb'), image = el('img'), desc = el('span');
      thumb.dataset.id = s.id;
      thumb.title = s.title+' · '+s.detail;
      image.alt = '';
      image.draggable = false;
      image.src = D.thumbnails[s.layers.color.src];
      desc.append(el('strong','',s.title),el('small','',s.detail));
      thumb.append(image,desc);
      thumb.onclick = () => {
        pause();
        showDrawer(false);
        const delta = group(s.group).indexOf(s) - group(shot.group).indexOf(shot);
        advance(delta);
      };
      buttons.set(s.id,thumb);
      rail.append(thumb);
    }
    rail.scrollTop = 0;
  }
  function caption(side,k) {
    const select = $('select'+side), link = $('png'+side);
    const layer = shot.layers[k];
    select.replaceChildren(...Object.entries(shot.layers).map(([key,val])=>new Option(val.caption,key)));
    select.value = k;
    select.title = '切换版本 · '+layer.description;
    link.href = layer.src;
    link.querySelector('span').textContent = size(k).join(' × ');
    link.title = '打开原始 PNG · '+layer.caption+' · '+size(k).join(' × ');
  }
  function hint() {
    $('hint').classList.toggle('marked',guide);
    $('hint').textContent = guide ? '青线为 F01 轮廓，虚线为参考接地行' :
      stage.classList.contains('zoomed') ? '拖动平移 · 按 Shift 拖动切图' :
      mode === 'slide' ? '拖动分界线对照 · 双击分界线居中' :
      shot.ring ? '拖动环视 · 滚轮缩放' : '拖动切图 · 滚轮缩放';
  }
  function controls() {
    const seq = group(shot.group);
    const label = count(seq.indexOf(shot)+1)+' / '+count(seq.length);
    $('position').textContent = $('counter').textContent = label;
    $('kicker').textContent = shot.group === 'body' ? shot.detail+' · K' :
      ({ref:'F01 · 三视图',ring:'E02-F01 · 左足',detail:'E02-F01 · 左足',cand:'CYCLES · 同机位'})[shot.group];
    $('shot').textContent = shot.title;
    $('note').textContent = shot.note;
    $('origin').hidden = !contains(shot,'ref');
    const pass = currentPass();
    $('referencePair').hidden = !contains(shot,'ref');
    press($('referencePair'),mode!=='single' && a==='ref' && b===pass);
    press($('revisions'),mode!=='single' && a===priorFor(pass) && b===pass);
    $('revisions').title = (priorFor(pass)==='r1match' ? 'R1 同光复渲' : shot.layers[D.r1passes[pass]].caption)+' 与 R2 对照 (C)';
    const stat = shot.group === 'ref' && D.stats[shot.camera];
    $('numbers').hidden = !stat;
    $('detailsMethod').hidden = !stat;
    if (stat) {
      const prior = D.baseline[shot.camera];
      $('priorRow').textContent = prior.row.toFixed(3);
      $('priorEdge').textContent = prior.p95.toFixed(3);
      $('rowError').textContent = stat.row.toFixed(3);
      $('edgeError').textContent = stat.p95.toFixed(3);
      const both = k => 'R1 为 '+prior[k].toFixed(3)+' px，R2 为 '+stat[k].toFixed(3)+' px';
      $('detailsMethod').textContent = '两版网格均以 '+stat.pitch+'° 俯角正交投影，误差按 F01 参考图像素计。第 '+
        stat.rows.join(' 至 ')+' 行左右边界的平均绝对误差，'+both('row')+'。最大误差，'+both('maximum')+
        '。从第 650 行向下并沿足底逐列取样，双向最近边界距离的第 95 百分位，'+both('p95')+
        '。这些指标只描述外轮廓，趾缝和表面细节仍需看图判断。';
    }
    $('helpers').hidden = !D.contours[shot.camera];
    $('candidates').hidden = shot.group !== 'cand';
    if (shot.group === 'cand') {
      $('options').replaceChildren();
      for (const k of candidateIDs) {
        const t = el('button','',shot.layers[k].caption);
        t.dataset.candidate = k;
        t.onclick = () => setVersion('A',k);
        press(t,a===k && mode!=='single');
        $('options').append(t);
      }
      $('sourceNote').textContent = shot.layers[mode==='single'?b:a].description;
    }
    press($('guide'),guide);
    for (const [id,t] of buttons) t.setAttribute('aria-current',String(id === shot.id));
    focusWithin($('rail'),buttons.get(shot.id));
    for (const t of $all('[data-pass]')) {
      t.hidden = !contains(shot,t.dataset.pass);
      press(t,t.dataset.pass === b);
    }
    for (const t of $all('button[data-mode]')) press(t,t.dataset.mode === mode);
    frame.dataset.mode = mode;
    caption('A',a);
    caption('B',b);
    seam.hidden = mode !== 'slide';
  }
  function guideSVG() {
    const g = D.contours[shot.camera];
    if (!g) return null;
    const ns = 'http://www.w3.org/2000/svg';
    const svg = document.createElementNS(ns,'svg');
    svg.setAttribute('viewBox','0 0 566 887');
    svg.setAttribute('class','contour');
    svg.setAttribute('aria-hidden','true');
    for (const tag of ['path','line']) {
      const shape = document.createElementNS(ns,tag);
      shape.setAttribute('vector-effect','non-scaling-stroke');
      if (tag === 'path') shape.setAttribute('d',g.path);
      else {
        shape.setAttribute('x1','0'); shape.setAttribute('x2','566');
        shape.setAttribute('y1',g.ground); shape.setAttribute('y2',g.ground);
      }
      svg.append(shape);
    }
    svg.style.display = guide ? '' : 'none';
    return svg;
  }
  function pane(side,key) {
    const layer = shot.layers[key];
    const lens = el('div','pane '+side), photo = el('figure','photo');
    const image = new Image();
    image.alt = shot.title+' · '+layer.caption;
    image.draggable = false;
    image.decoding = 'async';
    photo.append(image);
    const svg = guideSVG();
    if (svg) photo.append(svg);
    lens.append(photo);
    const ready = new Promise((resolve,reject) => {
      image.onerror = () => reject(layer.src);
      image.onload = () => {
        const [w,h] = D.sizes[layer.src];
        if (w !== image.naturalWidth || h !== image.naturalHeight) reject(layer.src+' · 图片尺寸已变更');
        else resolve();
      };
    });
    image.src = layer.src;
    return {lens,ready};
  }
  function render() {
    const id = ++serial;
    busy = true;
    controls();
    remember();
    $('error').hidden = $('loading').hidden = true;
    clearTimeout(renderTimer);
    renderTimer = setTimeout(()=>{$('loading').hidden = false;},220);
    const panels = mode === 'single' ? [pane('b',b)] : [pane('b',b),pane('a',a)];
    const sameFrame = images.dataset.family === (shot.ring||'') && shot.ring && images.dataset.mode === mode;
    if (!sameFrame) images.replaceChildren();
    Promise.all(panels.map(x=>x.ready)).then(() => {
      if (id !== serial) return;
      clearTimeout(renderTimer);
      $('loading').hidden = true;
      busy = false;
      images.dataset.family = shot.ring||'';
      images.dataset.mode = mode;
      images.replaceChildren(...panels.map(x=>x.lens));
      geometry();
      queueNext();
    }).catch(path => {
      if (id !== serial) return;
      clearTimeout(renderTimer);
      busy = false;
      pause();
      images.replaceChildren();
      $('loading').hidden = true;
      $('why').textContent = String(path);
      $('error').hidden = false;
    });
  }
  function queueNext() {
    prefetch = [];
    if (!shot.ring) return;
    const seq = D.shots.filter(s=>s.ring===shot.ring);
    const next = alternate(seq,shot,1);
    for (const key of (mode === 'single'?[b]:[a,b])) {
      if (!next.layers[key]) continue;
      const im = new Image();
      im.decoding = 'async';
      im.src = next.layers[key].src;
      prefetch.push(im);
    }
  }
  function metrics() {
    const [w,h] = size();
    const box = stage.getBoundingClientRect();
    const width = box.width / (mode === 'pair'?2:1), height = box.height;
    const fitScale = Math.min(width/w,height/h);
    const scale = view.scale ?? fitScale;
    return {box,width,height,w,h,scale,fitScale,px:w*scale,py:h*scale};
  }
  function alignSeam() {
    const percent = (split*100)+'%';
    seam.style.left = percent;
    seam.setAttribute('aria-valuenow',Math.round(split*100));
    const left = images.querySelector('.a');
    if (left) left.style.clipPath = mode === 'slide' ? 'inset(0 '+(100-split*100)+'% 0 0)' : '';
  }
  function geometry() {
    if (!shot || !stage.clientWidth || !stage.clientHeight) return;
    if (view.foot) {
      const {width,height,w,h}=metrics();
      view.scale=Math.min(width/(w*(shot.camera==='inner' ? .88 : .425)),height/(h*.445));
      view.x=.5;
      view.y=.75;
    }
    press($('macro'),view.foot);
    $('macro').querySelector('span').textContent = view.foot ? '恢复全图' : '放大足部';
    const {width,height,scale,fitScale,px,py} = metrics();
    const u = Math.min(.5,width/(2*px)), v = Math.min(.5,height/(2*py));
    view.x = clamp(view.x,u,1-u);
    view.y = clamp(view.y,v,1-v);
    const x = width/2-view.x*px, y = height/2-view.y*py;
    for (const p of $all('.photo')) {
      Object.assign(p.style,{left:x+'px',top:y+'px',width:px+'px',height:py+'px'});
      p.parentElement.style.backgroundColor = shot.group === 'body' ? '#dee2ea' : 'var(--mat)';
    }
    alignSeam();
    stage.classList.toggle('zoomed',scale > fitScale+1e-5);
    $('percent').textContent = Math.round(scale*100)+'%';
    press($('fit'),view.scale===null);
    press($('actual'),view.scale===1);
    hint();
  }
  function zoom(value,clientX,clientY) {
    pause();
    leaveFoot();
    const {box,width,height,w,h,scale,fitScale} = metrics();
    let x = 0,y = 0;
    if (Number.isFinite(clientX) && Number.isFinite(clientY)) {
      x = clientX-box.left;
      if (mode==='pair' && x >= width) x -= width;
      x -= width/2;
      y = clientY-box.top-height/2;
    }
    const target = clamp(value,Math.min(fitScale,.1),8);
    view.x += (x/w)*(1/scale-1/target);
    view.y += (y/h)*(1/scale-1/target);
    view.scale = target;
    geometry();
  }
  function resetView() {
    pause();
    view = fit();
    remember();
    geometry();
  }
  function toggleFoot() {
    if (!D.contours[shot.camera]) return;
    pause();
    view = {...fit(),foot:!view.foot};
    remember();
    geometry();
  }
  function leaveFoot() {
    if (!view.foot) return;
    view.foot=false;
    remember();
  }
  function pause() {
    playing = false;
    clearInterval(timer);
    setIcon($('play'),'play');
    $('play').querySelector('span').textContent = '自动环视';
    $('play').title = '自动环视 (A)';
    press($('play'),false);
  }
  function play() {
    if (playing) return pause();
    if (!shot.ring) {
      if (shot.group === 'body') {
        const key = shot.id.replace('legs_','bare_').replace('boots_','shoe_');
        open(byID.get(key),{right:b,m:mode});
      } else {
        const angle = ({inner:'270',back:'180',sweep:'315',lateral:'060',stride:'270',rear:'135',outer:'090',ankle:'330'})[shot.camera] || '000';
        open(byID.get('orbit_'+angle),{right:b,m:'single'});
      }
    }
    playing = true;
    setIcon($('play'),'pause');
    $('play').querySelector('span').textContent = '暂停环视';
    $('play').title = '暂停环视 (A)';
    press($('play'),true);
    timer = setInterval(()=> {
      if (!busy && !document.hidden) advance(1,{orbit:true,manual:false});
    },shot.ring === 'orbit'?380:870);
  }


  let drag, pinch;
  const touches = new Map();
  const center = () => {
    const [p,q] = [...touches.values()];
    return [(p.x+q.x)/2,(p.y+q.y)/2,Math.max(1,Math.hypot(q.x-p.x,q.y-p.y))];
  };
  stage.addEventListener('pointerdown',e => {
    if (e.button !== 0 || e.target.closest('#error')) return;
    pause();
    touches.set(e.pointerId,{x:e.clientX,y:e.clientY});
    const dividing = seam.contains(e.target);
    const target = dividing ? seam : stage;
    target.setPointerCapture(e.pointerId);
    if (touches.size > 1) {
      pinch = center();
      drag = null;
      return;
    }
    const kind = dividing ? 'seam' : !e.shiftKey && stage.classList.contains('zoomed') ? 'pan' : 'step';
    drag = {kind,x:e.clientX,y:e.clientY};
    stage.classList.add('dragging');
  });
  stage.addEventListener('pointermove',e => {
    if (!touches.has(e.pointerId)) return;
    touches.set(e.pointerId,{x:e.clientX,y:e.clientY});
    if (touches.size > 1) {
      const [x,y,d] = center();
      zoom(metrics().scale*d/pinch[2],x,y);
      pinch = [x,y,d];
      return;
    }
    if (!drag) return;
    const dx=e.clientX-drag.x, dy=e.clientY-drag.y;
    if (drag.kind === 'seam') {
      const rect = stage.getBoundingClientRect();
      split = clamp((e.clientX-rect.left)/rect.width);
      alignSeam();
    } else if (drag.kind === 'pan') {
      leaveFoot();
      const {px,py} = metrics();
      view.x -= dx/px;
      view.y -= dy/py;
      drag.x = e.clientX;
      drag.y = e.clientY;
      geometry();
    } else {
      const step = shot.ring==='orbit'?35:72;
      const n = Math.trunc(dx/step);
      if (n) {
        advance(-n,{orbit:!!shot.ring});
        drag.x += n*step;
      }
    }
  });
  function endDrag(e) {
    touches.delete(e.pointerId);
    if (drag?.kind === 'seam') remember();
    drag=null;
    stage.classList.remove('dragging');
  }
  ['pointerup','pointercancel','lostpointercapture'].forEach(type=>stage.addEventListener(type,endDrag));
  stage.addEventListener('wheel',e => {
    e.preventDefault();
    const rate = e.deltaMode ? .08 : e.ctrlKey ? .012 : .0019;
    zoom(metrics().scale*Math.exp(-e.deltaY*rate),e.clientX,e.clientY);
  },{passive:false});
  stage.addEventListener('dblclick',e => {
    if (seam.contains(e.target)) { split=.5; alignSeam(); remember(); return; }
    if (e.target.closest('#error')) return;
    if (stage.classList.contains('zoomed')) resetView();
    else zoom(metrics().fitScale*2.5,e.clientX,e.clientY);
  });
  seam.addEventListener('keydown',e => {
    if (!['ArrowLeft','ArrowRight','Home','End'].includes(e.key)) return;
    e.stopPropagation();
    e.preventDefault();
    split = e.key==='Home' ? 0 : e.key==='End' ? 1 : clamp(split + (e.key==='ArrowLeft'?-1:1)*(e.shiftKey ? .1 : .01));
    alignSeam(); remember();
  });
  function setFull(active) {
    immersive = active;
    document.body.classList.toggle('immersive',active);
    showDrawer(false);
    setIcon($('full'),active?'shrink':'full');
    $('full').title = active ? '退出全屏 (F)' : '全屏查看 (F)';
    $('full').setAttribute('aria-label',active?'退出全屏':'全屏查看');
    press($('full'),active);
  }
  async function toggleFull() {
    if (document.fullscreenElement) await document.exitFullscreen();
    else if (immersive) setFull(false);
    else {
      try { await document.documentElement.requestFullscreen(); }
      catch { setFull(true); }
    }
  }
  function information() {
    pause();
    $('detailsTitle').textContent = D.groups[shot.group]+' · '+shot.title;
    $('detailsNote').textContent = shot.note;
    $('sources').replaceChildren();
    const sources = mode === 'single' ? [b] : [a,b];
    for (const k of sources) {
      const data = shot.layers[k];
      const info = el('article');
      const link = el('a','',size(k).join(' × ')+'　原始 PNG ↗');
      link.target = '_blank'; link.rel = 'noopener'; link.href = data.src;
      info.append(el('strong','',data.caption),el('p','',data.description),link);
      $('sources').append(info);
    }
    $('detailsGuide').hidden = !D.contours[shot.camera];
    $('details').showModal();
  }
  function keyboard(e) {
    if (e.ctrlKey || e.metaKey || e.altKey || document.querySelector('dialog[open]')) return;
    if (e.target.matches('select') && ['ArrowLeft','ArrowRight','ArrowUp','ArrowDown','Home','End',' '].includes(e.key)) return;
    const key = e.key.length===1 ? e.key.toLowerCase() : e.key;
    const keys = {
      ArrowLeft:()=>advance(-1), ArrowRight:()=>advance(1),
      a:play, p:()=>switchMode('pair'), s:()=>switchMode('slide'), d:()=>switchMode('single'),
      c:()=>compare(), g:()=>compare(true),
      m:()=>setVersion('B',b==='color'?'clay':'color'), w:()=>setVersion('B','wire'),
      b:()=>setVersion('A',alternate(Object.keys(shot.layers),a,1)),
      v:()=>setVersion('B',alternate(Object.keys(shot.layers),b,1)),
      x:()=>setVersion('B',a), h:toggleGuide, z:toggleFoot, f:toggleFull, t:toggleRail,
      '-':()=>zoom(metrics().scale/1.3), '+':()=>zoom(metrics().scale*1.3), '=':()=>zoom(metrics().scale*1.3),
      '0': resetView, '1':()=>zoom(1), r:()=>{ pause();open(shot); },
      Home:()=>{ pause();open(D.shots[0]); }, i:information,
      '?':()=>{ pause();$('help').showModal(); },
      Escape:()=>{ if(immersive) toggleFull(); else if(drawer) showDrawer(false); else if(playing) pause(); else resetView(); }
    };
    if (Object.hasOwn(keys,key)) {
      e.preventDefault();
      if (e.repeat && !['ArrowLeft','ArrowRight','-','+','='].includes(key)) return;
      keys[key]();
    }
  }
  for (const side of selectors) {
    $('select'+side).onchange = e => { setVersion(side,e.target.value); e.target.blur(); };
    $('select'+side).onpointerdown = pause;
  }
  for (const t of $all('button[data-mode]')) t.onclick = () => switchMode(t.dataset.mode);
  for (const t of $all('button[data-pass]')) t.onclick = () => setVersion('B',t.dataset.pass);
  for (const t of $all('.close')) t.onclick = () => t.closest('dialog').close();
  for (const d of $all('dialog')) d.onclick = e => {
    const box = d.getBoundingClientRect();
    if (e.target === d && (e.clientX < box.left || e.clientX > box.right || e.clientY < box.top || e.clientY > box.bottom)) d.close();
  };
  $('prev').onclick = () => advance(-1);
  $('next').onclick = () => advance(1);
  $('swap').onclick = () => setVersion('B',a);
  $('home').onclick = () => { pause(); showDrawer(false);open(D.shots[0]); };
  $('guide').onclick = toggleGuide;
  $('revisions').onclick = () => compare();
  $('referencePair').onclick = () => compare(true);
  $('macro').onclick = toggleFoot;
  $('full').onclick = toggleFull;
  $('keys').onclick = () => { pause(); $('help').showModal(); };
  $('info').onclick = information;
  $('method').onclick = information;
  $('more').onclick = () => zoom(metrics().scale*1.3);
  $('less').onclick = () => zoom(metrics().scale/1.3);
  $('fit').onclick = resetView;
  $('actual').onclick = () => zoom(1);
  $('reset').onclick = () => { pause(); open(shot); };
  $('play').onclick = play;
  $('toggle').onclick = toggleRail;
  $('veil').onclick = $('dismiss').onclick = () => showDrawer(false);
  $('retry').onclick = render;
  document.addEventListener('fullscreenchange',()=>setFull(!!document.fullscreenElement));
  document.addEventListener('keydown',keyboard);
  window.addEventListener('hashchange',route);
  narrow.addEventListener('change',()=>showDrawer(false));
  new ResizeObserver(geometry).observe(stage);
  showDrawer(false);
  route();
})();

