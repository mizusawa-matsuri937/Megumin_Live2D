(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const G = window.E03Gallery;
  const {clamp,wrap} = G;
  const data = window.E03;
  let gallery;
  try { gallery = G.normalise(data); }
  catch (err) {
    $('fault').hidden = false;
    $('message').textContent = err.message+'。请检查 art/data.js。';
    $('retry').onclick = () => location.reload();
    $('solo').hidden = true;
    return;
  }
  const app = $('app'), stage = $('stage'), canvas = $('canvas');
  const side = $('referencePane'), front = $('mainPane');
  const mobile = matchMedia('(max-width:900px)');
  const pressed = (node,b) => node.setAttribute('aria-pressed',String(!!b));
  const icon = (node,id) => node.querySelector('use').setAttribute('href','#i-'+id);
  const set = (id,str) => { $(id).textContent = str; };
  const make = (name,text,cls) => {
    const e = document.createElement(name);
    if (text != null) e.textContent = text;
    if (cls) e.className = cls;
    return e;
  };
  const wideName = key => G.groups[key]?.[1] || key;
  const itemFor = frame => gallery.byId.get(frame.id);
  const frameName = frame => {
    const item = itemFor(frame);
    const fields = [frame.id, item.title, frame.variant, G.label('mode',frame.mode), G.label('step',frame.step)];
    if (frame.label) fields.push(frame.label);
    return fields.join(' · ');
  };
  const compact = f => [f.id, f.variant, G.label('mode',f.mode), G.label('step',f.step)].join(' · ');
  const rawLink = (url,title) => {
    const a = make('a',title);
    a.target = '_blank'; a.rel = 'noopener'; a.href = url;
    return a;
  };
  const groupButtons = new Map(), thumbs = new Map(), lastItem = new Map();
  for (const id of ['report','qa','blend']) if (data[id]) $(id).href = data[id];
  if (data.model) $('blend').href = data.model;

  let f, ref, layout = 'single', cut = .5, ruler = false, playing = false;
  let group, item, angles = [], comparisons = [], generation = 0;
  let photo, twin, snapshot, loaded = false, enterTimer, spinTimer, lastHash;
  const viewport = {kind:'fit',scale:1,x:.5,y:.5};
  const resetView = () => Object.assign(viewport,{kind:'fit',scale:1,x:.5,y:.5});
  const focusView = () => app.classList.contains('focus');
  const visibleRail = () => mobile.matches ? app.classList.contains('drawer') :
    (focusView() ? $('rail').classList.contains('force') : !app.classList.contains('compact'));
  const compareOn = () => layout !== 'single' && !!ref;

  function reveal(el,parent,axis) {
    if (!el || !parent.clientWidth) return;
    const box = el.getBoundingClientRect(), windowBox = parent.getBoundingClientRect();
    if (axis === 'x') {
      if (box.left < windowBox.left) parent.scrollLeft += box.left-windowBox.left-6;
      if (box.right > windowBox.right) parent.scrollLeft += box.right-windowBox.right+6;
    } else {
      if (box.top < windowBox.top) parent.scrollTop += box.top-windowBox.top-4;
      if (box.bottom > windowBox.bottom) parent.scrollTop += box.bottom-windowBox.bottom+4;
    }
  }
  function rail(open) {
    app.classList.toggle('drawer', mobile.matches && !!open);
    if (!mobile.matches && open != null) {
      if (focusView()) $('rail').classList.toggle('force',!!open);
      else app.classList.toggle('compact',!open);
    }
    $('toggle').setAttribute('aria-expanded',String(visibleRail()));
    reveal(thumbs.get(item?.id),$('list'),'y');
  }
  function buildMenu() {
    for (const [key,batch] of gallery.menu) {
      if(!batch.length)continue;const name = G.groups[key]?.[0] || key;
      const b = make('button',name);
      b.disabled = !batch.length;
      b.dataset.group = key;
      b.title = wideName(key) + (batch.length ? ' · '+batch.length+' 项' : ' · 尚无图像');
      b.onclick = () => selectGroup(key);
      groupButtons.set(key,b);
      $('groups').append(b);
      if (batch.length) $('group').add(new Option(wideName(key),key));
    }
    $('group').onchange = e => selectGroup(e.target.value);
  }
  function selectGroup(key) {
    const target = lastItem.get(key) || gallery.menu.get(key)?.[0];
    if (target) goItem(target, false);
  }
  function refreshList() {
    if (group !== item.group) {
      group = item.group; thumbs.clear();
      for (const [key,b] of groupButtons) pressed(b,key===group);
      $('group').value = group;
      reveal(groupButtons.get(group),$('groups'),'x');
      $('list').replaceChildren();
      for (const record of gallery.menu.get(group)) {
        const first = G.defaults(record);
        const b = make('button',null,'entry');
        b.dataset.id = record.id;
        b.title = record.id+' · '+record.title;
        const img = make('img'); img.alt = ''; img.loading = 'lazy'; img.decoding = 'async';
        img.onerror = () => { img.onerror = null; if (img.getAttribute('src')!==first.src) img.src=first.src; };
        img.src = record.thumb || first.thumb || first.src;
        const text = make('span');
        const cameras = G.ring(record,first).length;
        text.append(make('small',record.id + (cameras > 1 ? '　·　'+cameras+' 机位' : '')),make('b',record.title));
        b.append(img,text);
        b.onclick = () => goItem(record,true);
        thumbs.set(record.id,b); $('list').append(b);
      }
    }
    const batch = gallery.menu.get(group);
    lastItem.set(group,item);
    for (const [id,b] of thumbs) pressed(b,id===item.id);
    $('count').replaceChildren(make('em',String(batch.indexOf(item)+1)), ' / '+batch.length);
    reveal(thumbs.get(item.id),$('list'),'y');
  }
  function noteFor(frame) {
    const fallback = {
      rest:'用同机位分界线检查发顶、肩线、腕位、膝轴与足底。标尺以保存的正交相机范围计算。',
      poses:'观察头肩关系、四肢轮廓和支撑位置。各图为离散姿态，运动中的接触情况以几何检查记录为准。',
      neck:'核对后颈至衣领的曲线、下颌和鬓发间隙，以及抬臂时的肩峰与袖口。',
      arms:'检查肘窝、腕口、手指和手套边缘。握杆接触需要结合距离记录判断。',
      legs:'观察腰线、短裤开口、膝部体积与小腿弧度。注意分辨正常转向与局部折痕。',
      feet:'检查踝部和鞋口，观察足跟、前掌与地面的位置。支撑数据见 QA。',
      tech:'工程辅助图。请按图例和制作说明核对数据口径。',
      compare:'切换候选，或用并排和滑动对照同一机位。对照时缩放和平移同步。'
    };
    return [itemFor(frame).note, frame.note].filter(Boolean).join('\n') || fallback[frame.group] || '查看本图说明和原始文件。';
  }
  function facet(id,axis) {
    const row = $(id), values = G.facets(item,axis);
    row.replaceChildren();
    if (values.length < 2) return;
    const count = values.reduce((n,v) => n+String(G.label(axis,v)).length,0);
    if (values.length > (axis === 'step' ? 4 : 3) || count > (axis === 'mode' ? 9 : 15)) {
      const select = make('select');
      select.setAttribute('aria-label',row.getAttribute('aria-label'));
      for (const v of values) select.add(new Option(G.label(axis,v),v));
      select.value = f[axis]; select.onchange = () => choose(axis,select.value);
      row.append(select);
      return;
    }
    for (const v of values) {
      const b = make('button',G.label(axis,v));
      b.dataset.value = v; b.title = G.label(axis,v);
      if (axis === 'mode' && ['material','clay'].includes(v)) b.prepend(make('i',null,'swatch '+v));
      const selected = f[axis]===v;
      pressed(b,selected);
      const target = G.nearest(item,f,axis,v);
      if (!selected && target?.pair !== f.pair) b.title += ' · 切到已记录的 '+(target?.label || '对应机位');
      b.onclick = () => choose(axis,v);
      row.append(b);
    }
  }
  function options(node,pairs,selected) {
    const signature = JSON.stringify(pairs);
    if (node.dataset.signature !== signature) {
      node.dataset.signature = signature; node.replaceChildren();
      for (const [id,label] of pairs) node.add(new Option(label,String(id)));
    }
    node.value = String(selected);
  }
  function chrome() {
    set('code',item.id); set('title',item.title); $('title').title = item.title;
    set('section',wideName(item.group)+(f.label?' · '+f.label:'')+' · '+G.caption(f));
    set('note',noteFor(f));
    $('heading').title = frameName(f);
    refreshList();
    for (const [id,axis] of [['modes','mode'],['steps','step'],['variants','variant']]) facet(id,axis);
    for (const b of $('layouts').children) {
      b.disabled = b.dataset.view !== 'single' && !ref;
      pressed(b,layout===b.dataset.view);
    }
    $('compare').hidden = $('rawRef').hidden = !compareOn();
    if (compareOn()) {
      options($('reference'), comparisons.map((r,i)=>[i,compact(r)+' · '+itemFor(r).title]), comparisons.indexOf(ref));
      $('reference').title = frameName(ref);
      set('current','主图　'+compact(f));
      $('current').title = frameName(f);
      $('rawRef').href = ref.src;
      $('rawRef').title = '查看参照原图 · '+frameName(ref);
    }
    $('rawMain').href = f.src;
    $('rawMain').title = '查看原始文件 · '+frameName(f);
    options($('angle'),angles.map((r,i) => [r.i, (r.label || (angles.length>1 ? '机位 '+(i+1) : '单机位'))+(angles.length>1?'　'+(i+1)+' / '+angles.length:'')]),f.i);
    $('angle').disabled = angles.length < 2;
    $('prev').disabled = $('next').disabled = angles.length < 2 && gallery.menu.get(item.group).length < 2;
    $('play').disabled = angles.length < 2;
    $('prev').title = angles.length>1 ? '上一机位 (←)' : '上一条目 (←)';
    $('next').title = angles.length>1 ? '下一机位 (→)' : '下一条目 (→)';
    $('ruler').hidden = !f.ruler;
    pressed($('ruler'),ruler);
    stage.classList.toggle('ring',angles.length>1);
    stage.classList.toggle('slide',layout==='slide');
    stage.classList.toggle('pair',layout==='pair');
    $('divider').hidden = layout !== 'slide';
    side.hidden = !compareOn();
    updateCut(cut);
  }
  function store() {
    const h = G.encode(f,layout,ref,ruler,cut);
    if (h === location.hash) return;
    try { history.replaceState(null,'',h); }
    catch { lastHash=h; location.replace(h); }
  }
  function updateCut(x) {
    cut = clamp(x,.01,.99);
    canvas.style.setProperty('--cut',cut*100+'%');
    $('divider').setAttribute('aria-valuenow',String(Math.round(cut*100)));
  }
  function show(next,opts={}) {
    if (!next) return;
    if (!opts.spin) stop();
    const sameItem = item?.id === next.id;
    const oldRef = opts.ref === undefined ? ref : opts.ref;
    f = next; item = itemFor(f);
    comparisons = G.candidates(gallery,f);
    ref = G.reference(gallery,f,oldRef);
    layout = ref ? (opts.layout || layout) : 'single';
    if (opts.reset) resetView();
    if (!sameItem || opts.reset) cut = .5;
    if (opts.cut != null) cut = opts.cut;
    ruler = !!f.ruler && (opts.ruler ?? ruler);
    angles = G.ring(item,f);
    if (playing && angles.length < 2) stop();
    chrome();
    store();
    display();
  }
  function fromHash() {
    const read = G.decode(gallery,location.hash);
    show(read.f,{...read,reset:true});
  }
  function goItem(target,keep=false) {
    if (!target?.frames.length) return;
    const sameGroup = keep && target.group===group;
    const next = sameGroup ? G.nearest(target,f) : G.defaults(target);
    const nextLayout = sameGroup ? layout : (target.defaultView || 'single');
    const keepFraming = sameGroup && next.pair===f.pair;
    const oldRef = sameGroup && ref && ref.id!==item.id ? ref : null;
    show(next,{layout:nextLayout,reset:!keepFraming,ref:oldRef});
    if (mobile.matches) rail(false);
  }
  function moveItem(step) {
    const batch = gallery.menu.get(item.group);
    if (batch.length>1) {
      const railFocused = $('list').contains(document.activeElement);
      goItem(batch[wrap(batch.indexOf(item)+step,batch.length)],true);
      if (railFocused) thumbs.get(item.id)?.focus({preventScroll:true});
    }
  }
  function rotate(step,auto=false) {
    if (angles.length<2) { if (!auto) moveItem(step); return; }
    show(angles[wrap(angles.indexOf(f)+step,angles.length)],{spin:auto});
  }
  function choose(axis,value) {
    const selected = G.nearest(item,f,axis,value);
    if (selected && selected!==f) {
      // Change both sides when the comparison was showing matching passes.
      const nextRef = !ref || f[axis]!==ref[axis] ? ref : {...ref,[axis]:value};
      show(selected,{ref:nextRef});
    }
  }
  function cycle(axis,dir=1) {
    const values = G.facets(item,axis);
    if (values.length > 1) choose(axis,values[wrap(values.indexOf(f[axis])+dir,values.length)]);
  }
  function mode(name) { choose('mode',f.mode===name?'material':name); }
  function view(name) {
    if (name!=='single' && !ref) return;
    show(f,{layout:name});
  }
  function swap() {
    if (!ref) return;
    const start = f;
    show(ref,{ref:start,layout:layout==='single'?'pair':layout});
  }
  function stop() {
    playing=false; clearTimeout(spinTimer);
    icon($('play'),'play'); $('play').querySelector('span').textContent = '环视';
    $('play').title = '自动环视 (A)'; pressed($('play'),false);
  }
  function schedule() {
    clearTimeout(spinTimer);
    if (playing && loaded) spinTimer=setTimeout(()=>rotate(1,true),clamp(+data.delay||1100,350,5000));
  }
  function play() {
    if (playing || angles.length<2) return stop();
    playing=true; pressed($('play'),true);
    icon($('play'),'pause'); $('play').querySelector('span').textContent='暂停';
    $('play').title='暂停环视 (A)';
    schedule();
  }
  function load(frame) {
    return new Promise((resolve,reject) => {
      const img = new Image();
      img.alt=frameName(frame); img.draggable=false; img.decoding='async';
      img.onload = async () => {
        if (img.decode) { try { await img.decode(); } catch { /* Natural dimensions below confirm availability. */ } }
        if (!img.naturalWidth || !img.naturalHeight) return reject(Error('原图尺寸不可用\n'+frame.src));
        resolve(img);
      };
      img.onerror = () => reject(Error('无法读取原图\n'+frame.src));
      img.src=frame.src;
    });
  }
  function guide(frame) {
    const layer = make('div',null,'guide');
    if (!frame?.ruler) return layer;
    const {zTop,zBottom,sole=.018,crown=1.1555,height=.205} = frame.ruler;
    if (!(zTop>zBottom && height>0)) return layer;
    for (let k=0;k<=6;k++) {
      const z = crown-k*height;
      if (z<=sole || z<zBottom || z>zTop) continue;
      add(z,k===0 ? '发顶' : k===1 ? '1 H · 下颏' : k+' H', k<2 ? 'head' : '');
    }
    add(sole,((crown-sole)/height).toFixed(4)+' H · '+(sole===0?'鞋底':'足底'),'foot');
    function add(z,text,kind) {
      const tick = make('div',null,'tick '+kind);
      tick.dataset.y = String((zTop-z)/(zTop-zBottom));
      tick.append(make('b',text)); layer.append(tick);
    }
    return layer;
  }
  async function display() {
    const token = ++generation;
    const main = f, r = compareOn() ? ref : null;
    loaded=false; clearTimeout(enterTimer);
    $('pending').hidden = $('fault').hidden = true;
    $('canvas').style.visibility='hidden'; set('size','');
    enterTimer = setTimeout(()=>{ if (token===generation) $('pending').hidden=false; },180);
    try {
      const [a,b] = await Promise.all([load(main),r && load(r)]);
      if (token!==generation) return;
      if (b && !G.registered(a.naturalWidth,a.naturalHeight,b.naturalWidth,b.naturalHeight))
        throw Error('主图与参照图画幅比例不一致，已暂停对照。请选择其他参照或切回单图。');
      photo = a; twin = b || null;
      $('mainLayer').replaceChildren(a,guide(main));
      $('referenceLayer').replaceChildren(...(b ? [b,guide(r)] : []));
      set('size',a.naturalWidth+' × '+a.naturalHeight);
      loaded=true; resize();
      $('canvas').style.visibility='';
      schedule();
    } catch (err) {
      if (token!==generation) return;
      stop(); $('mainLayer').replaceChildren(); $('referenceLayer').replaceChildren();
      set('message',err.message); $('fault').hidden=false; $('solo').hidden=!r;
    } finally {
      if (token===generation) { clearTimeout(enterTimer); $('pending').hidden=true; }
    }
  }
  function geometry() {
    const W=front.clientWidth, H=front.clientHeight;
    const w=photo.naturalWidth, h=photo.naturalHeight;
    const fit=Math.min(W/w,H/h,1);
    const scale=viewport.kind==='native' ? 1 : viewport.kind==='fit' ? fit : clamp(viewport.scale,fit*.5,Math.max(8,fit*12));
    return {W,H,w,h,fit,scale,width:w*scale,height:h*scale};
  }
  function resize() {
    if (!loaded || !photo || !front.clientWidth || !front.clientHeight) return;
    const g = geometry();
    const {width,height,scale,W,H,fit}=g;
    const dx=Math.min(.5,W/(2*width)),dy=Math.min(.5,H/(2*height));
    viewport.x=clamp(viewport.x,dx,1-dx); viewport.y=clamp(viewport.y,dy,1-dy);
    const align = scale===1 ? Math.round : v=>v;
    const x=align(W/2-width*viewport.x), y=align(H/2-height*viewport.y);
    snapshot = {...g,x,y};
    draw(photo);
    if (twin) draw(twin);
    function draw(img) {
      img.style.width=width+'px'; img.style.height=height+'px';
      img.style.transform='translate3d('+x+'px,'+y+'px,0)';
      const lines=img.nextElementSibling;
      lines.hidden=!ruler;
      if (ruler) for (const tick of lines.children) tick.style.top=(y+height*(+tick.dataset.y))+'px';
    }
    set('percent',Math.round(scale*100)+'%');
    stage.classList.toggle('zoom',scale>fit+1e-6);
    pressed($('fit'),viewport.kind==='fit'); pressed($('actual'),viewport.kind==='native');
    $('less').disabled=scale<=fit*.50001; $('more').disabled=scale>=Math.max(8,fit*12)-1e-6;
    const help = [];
    if (layout==='slide') help.push('拖动分界线');
    if (scale>fit+1e-6) help.push('拖动平移');
    if (angles.length>1) help.push((scale>fit+1e-6?'Shift + ':'')+'横拖环视');
    help.push('滚轮缩放');
    set('hint',help.join('　·　'));
  }
  function setZoom(scale,source,dest,initial=snapshot) {
    if (!initial || !loaded) return;
    const {fit,W,H,w,h,x,y,width,height}=initial;
    const anchor=source || {x:W/2,y:H/2}, end=dest || anchor;
    const s=clamp(scale,fit*.5,Math.max(8,fit*12));
    viewport.kind='custom'; viewport.scale=s;
    viewport.x=(anchor.x-x)/width-(end.x-W/2)/(w*s);
    viewport.y=(anchor.y-y)/height-(end.y-H/2)/(h*s);
    resize();
  }
  function zoom(factor,point) { stop(); if (snapshot) setZoom(snapshot.scale*factor,point); }
  function fit() { stop(); resetView(); resize(); }
  function actual() { stop(); viewport.kind='native'; resize(); }
  function toggleRuler() {
    if (!f.ruler) return;
    ruler=!ruler; pressed($('ruler'),ruler); resize(); store();
  }
  const pointers=new Map();
  let drag=null,lastDrag=0;
  const local=(e,rect)=>({x:e.clientX-rect.left,y:e.clientY-rect.top});
  function pairTouch() {
    const [a,b]=pointers.values();
    return {x:(a.x+b.x)/2,y:(a.y+b.y)/2,span:Math.max(2,Math.hypot(a.x-b.x,a.y-b.y))};
  }
  stage.addEventListener('pointerdown', e => {
    if (e.button!==0 || !snapshot || (!loaded && !drag)) return;
    const divider = e.target.closest('#divider');
    const pane=e.target.closest('.pane');
    if (!pane && !divider) return;
    stop();
    const rect=drag?.rect || (divider ? canvas : pane).getBoundingClientRect();
    const p=local(e,rect);
    pointers.set(e.pointerId,p);
    stage.setPointerCapture(e.pointerId);
    if (pointers.size===2) {
      drag={type:'pinch',rect,initial:snapshot,start:pairTouch(),moved:true};
      return;
    }
    if (pointers.size>2) return;
    const translate=snapshot.scale>snapshot.fit+1e-6 && (!e.shiftKey || angles.length<2);
    const type = divider ? 'cut' : translate ? 'pan' : angles.length>1 ? 'ring' : 'idle';
    drag={type,rect,start:p,initial:snapshot,cx:viewport.x,cy:viewport.y,ring:angles,index:angles.indexOf(f),moved:false};
  });
  stage.addEventListener('pointermove', e => {
    if (!drag || !pointers.has(e.pointerId)) return;
    const {type,initial:g,rect,start}=drag, p=local(e,rect);
    pointers.set(e.pointerId,p);
    if (type==='pinch') {
      if (pointers.size!==2) return;
      const now=pairTouch();
      setZoom(g.scale*now.span/start.span,start,now,g);
      return;
    }
    const dx=p.x-start.x,dy=p.y-start.y;
    if (Math.hypot(dx,dy)<3 && !drag.moved) return;
    drag.moved=true;
    if (type==='cut') updateCut(p.x/rect.width);
    if (type==='pan') {
      viewport.x=drag.cx-dx/g.width; viewport.y=drag.cy-dy/g.height;
      stage.classList.add('drag'); resize();
    }
    if (type==='ring') {
      const spacing=clamp(rect.width/drag.ring.length,30,95);
      const next=drag.ring[wrap(drag.index+Math.round(dx/spacing),drag.ring.length)];
      if (next && next!==f) show(next);
    }
  });
  for (const event of ['pointerup','pointercancel','lostpointercapture']) stage.addEventListener(event,e=>{
    if (!pointers.delete(e.pointerId)) return;
    if (drag?.moved) lastDrag=performance.now();
    if (drag?.type==='cut') {
      if (event==='pointerup' && drag.moved) updateCut(local(e,drag.rect).x/drag.rect.width);
      store();
    }
    stage.classList.remove('drag');
    drag=pointers.size ? {...drag,type:'idle'} : null;
  });
  stage.addEventListener('dblclick',e=>{
    if (performance.now()-lastDrag<300 || !loaded) return;
    const target=document.elementFromPoint(e.clientX,e.clientY);
    if (target?.closest('#divider')) {updateCut(.5);store();return;}
    const pane=target?.closest('.pane'); if (!pane) return;
    stop();
    if (snapshot.scale>snapshot.fit+1e-6) fit();
    else {
      const p=local(e,pane.getBoundingClientRect());
      setZoom(snapshot.fit<.99?1:2,p,{x:snapshot.W/2,y:snapshot.H/2});
      if (viewport.scale===1) {viewport.kind='native';resize();}
    }
  });
  stage.addEventListener('wheel',e=>{
    if (!loaded || !e.deltaY) return;
    const pane=e.target.closest('.pane') || (e.target.closest('#divider') ? canvas : null);
    if (!pane) return;
    e.preventDefault();
    const d=clamp(e.deltaY*(e.deltaMode?18:1),-180,180);
    zoom(Math.exp(-d*(e.ctrlKey ? .012 : .0028)),local(e,pane.getBoundingClientRect()));
  },{passive:false});
  $('divider').onkeydown = e => {
    const x={ArrowLeft:cut-.01,ArrowRight:cut+.01,Home:.01,End:.99}[e.key];
    if (x==null) return;
    e.preventDefault(); updateCut(x); store();
  };
  function expand(on) {
    app.classList.toggle('focus',on);
    $('rail').classList.remove('force');
    const label=on?'退出全屏':'全屏查看';
    $('expand').title=label+' (F)';
    $('expand').setAttribute('aria-label',label);
    icon($('expand'),on?'small':'full'); pressed($('expand'),on);
    rail(); resize();
  }
  async function full() {
    if (document.fullscreenElement) {
      try { await document.exitFullscreen(); } catch { expand(false); }
    } else if (focusView()) expand(false);
    else {
      expand(true);
      if (app.requestFullscreen) try { await app.requestFullscreen(); } catch { /* In-window focus remains available. */ }
    }
  }
  function pop(info) {
    stop();
    $('keys').hidden=info; $('info').hidden=!info;
    set('popTitle',info?item.id+' · '+item.title:'操作与快捷键');
    if (info) {
      set('context',noteFor(f));
      $('sources').replaceChildren(); $('extra').replaceChildren();
      for (const [frame,img,where] of [[f,photo,'主图'],[compareOn()?ref:null,twin,'参照']]) {
        if (!frame) continue;
        const box=make('div');
        box.append(make('b',where+'　'+frameName(frame)),make('br'),rawLink(frame.src,frame.src));
        const bits = [loaded && img ? img.naturalWidth+' × '+img.naturalHeight : '', '机位 '+frame.pair, frame.source].filter(Boolean);
        box.append(make('p',bits.join('　·　')));
        if (where==='参照') box.append(make('p',noteFor(frame)));
        $('sources').append(box);
      }
      const links = [...(item.links||[]),...(f.links||[]),...(data.links||[])];
      for (const link of links) if (link?.href) $('extra').append(rawLink(link.href,link.title || link.href));
      $('extra').append(rawLink($('report').getAttribute('href'),'制作说明'),rawLink($('qa').getAttribute('href'),'QA 记录'));
    }
    $('popup').showModal();
  }
  $('dismiss').onclick=()=>$('popup').close();
  $('popup').onclick = e => {
    if (e.target!==$('popup')) return;
    const r=e.target.getBoundingClientRect();
    if (e.clientX<r.left || e.clientX>r.right || e.clientY<r.top || e.clientY>r.bottom) e.target.close();
  };
  $('help').onclick=()=>pop(false);
  $('details').onclick=()=>pop(true);
  $('toggle').onclick=()=>rail(!visibleRail());
  $('close').onclick=$('veil').onclick=()=>rail(false);
  $('home').onclick=()=>{goItem(gallery.home);resetView();resize();};
  for (const b of $('layouts').children) b.onclick=()=>view(b.dataset.view);
  $('expand').onclick=full;
  $('swap').onclick=swap;
  $('reference').onchange=e=>show(f,{ref:comparisons[+e.target.value]});
  $('angle').onchange=e=>show(item.frames[+e.target.value]);
  $('prev').onclick=()=>rotate(-1); $('next').onclick=()=>rotate(1);
  $('play').onclick=play; $('ruler').onclick=toggleRuler;
  $('less').onclick=()=>zoom(1/1.35); $('more').onclick=()=>zoom(1.35);
  $('fit').onclick=fit; $('actual').onclick=actual;
  $('retry').onclick=()=>show(f);
  $('solo').onclick=()=>view('single');
  window.addEventListener('hashchange',()=>{
    if (lastHash===location.hash) { lastHash=null;return; }
    fromHash();
  });
  document.addEventListener('fullscreenchange',()=>expand(!!document.fullscreenElement));
  document.addEventListener('visibilitychange',()=>{if(document.hidden)stop();});
  mobile.addEventListener('change',()=>rail());
  window.addEventListener('keydown',e=>{
    if (e.ctrlKey || e.metaKey || e.altKey || e.defaultPrevented || e.isComposing || $('popup').open || e.target?.tagName==='SELECT') return;
    const k=e.key.toLowerCase();
    if (k==='arrowleft' || k==='arrowright') rotate(k==='arrowleft'?-1:1);
    else if (k==='arrowup' || k==='arrowdown') moveItem(k==='arrowup'?-1:1);
    else if (k==='[' || k===']') cycle('step',k==='['?-1:1);
    else if (k==='+' || k==='=') zoom(1.35);
    else if (k==='-' || k==='_') zoom(1/1.35);
    else if (e.repeat) return;
    else if (k==='escape') {
      if (app.classList.contains('drawer')) rail(false);
      else if (focusView()) full();
      else if (playing) stop();
      else fit();
    } else if (k==='0') fit();
    else if (k==='1') actual();
    else if (k==='a') play();
    else if (k==='b') swap();
    else if (k==='m') mode('clay');
    else if (k==='j') mode(G.facets(item,'mode').includes('rig')?'rig':'joints');
    else if (k==='h') toggleRuler();
    else if (k==='q') cycle('variant');
    else if (k==='d') view('single');
    else if (k==='p') view('pair');
    else if (k==='s') view('slide');
    else if (k==='f') full();
    else if (k==='i') pop(true);
    else if (k==='t') rail(!visibleRail());
    else if (k==='r') show(G.defaults(item),{reset:true,layout:'single',ruler:false,ref:null});
    else if (k==='home') $('home').click();
    else if (k==='?' || k==='/') pop(false);
    else return;
    e.preventDefault();
  });
  new ResizeObserver(resize).observe(stage);
  buildMenu(); rail(); fromHash();
})();
