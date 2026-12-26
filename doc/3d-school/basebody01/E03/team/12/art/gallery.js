/* Pure operations on a finite collection of recorded, discrete camera views. */
(function (root, make) {
  'use strict';
  if (typeof module === 'object' && module.exports) module.exports = make();
  else root.E03Gallery = make();
})(globalThis, function () {
  'use strict';
  const groups = {
    rest: ['静止回归', '静止姿态回归'],
    poses: ['整身姿态', '整身姿态'],
    neck: ['头颈与肩', '头颈与肩关节'],
    arms: ['手臂与手', '手臂、手腕与双手'],
    legs: ['躯干与腿', '躯干与下肢'],
    feet: ['足部接地', '足部与接地'],
    tech: ['技术结构', '技术结构'],
    compare: ['修正对照', '候选与修正记录']
  };
  const modes = {
    material: '材质', clay: '白模', rig: '骨架', weight: '权重', wire: '线框',
    proxy: '代理', section: '截面', joints: '关节', cage: '控制网格'
  };
  const steps = {start:'起始', mid:'中间', target:'目标', return:'复位'};
  const titles = {mode:modes, step:steps};
  const wrap = (x,n) => ((x % n) + n) % n;
  const clamp = (x,lo,hi) => Math.min(hi,Math.max(lo,x));
  const label = (axis,v) => titles[axis]?.[v] || v;
  const caption = f => [f.variant, label('mode',f.mode), label('step',f.step)].join(' · ');
  const sameLook = (a,b) => a.mode === b.mode && a.step === b.step && a.variant === b.variant;
  const matchCamera = (a,b) => a.pair === b.pair && a.src !== b.src;
  function normalise(data) {
    const items = [], byId = new Map(), pairs = new Map(), menu = new Map();
    for (const group of Object.keys(groups)) menu.set(group, []);
    for (const original of data?.items || []) {
      if (!original?.id || !original.frames?.length) continue;
      const id = String(original.id);
      if (byId.has(id)) throw new Error('重复编号 '+id);
      const item = {...original, id, title:original.title || id, group:original.group || 'poses', frames:[]};
      item.frames = original.frames.filter(f => f?.src).map((frame,i) => {
        const {src} = frame;
        const angle = Number.isFinite(+frame.angle) ? +frame.angle : 0;
        const variant = String(frame.variant || 'E03'), mode = frame.mode || 'material', step = frame.step || 'target';
        const label = frame.label || (frame.angle == null ? '' : angle+'°');
        const implicit = ['poses', 'rest'].includes(item.group) ? item.group : id;
        const pair = frame.pair ? String(frame.pair) : implicit+'@'+angle;
        const f = {...frame, src, id, i, angle, variant, mode, step, label, pair, group:item.group};
        if (!pairs.has(pair)) pairs.set(pair, []);
        pairs.get(pair).push(f);
        return f;
      });
      if (!item.frames.length) continue;
      items.push(item);
      if (!menu.has(item.group)) menu.set(item.group, []);
      menu.get(item.group).push(item);
      byId.set(id, item);
    }
    if (!items.length) throw new Error('图册清单没有可显示的图片');
    const home = byId.get(data.home) || byId.get('P09') || items[0];
    return {items, menu, byId, pairs, home};
  }
  // Prefer an explicitly captured match. Never synthesize a missing state.
  function nearest(item, base, axis, value) {
    const candidates = item.frames.filter(f => !axis || f[axis] === value);
    if (!candidates.length) return null;
    const ref = base || {step:'target', mode:'material', variant:'E03', angle:0};
    const score = f => (f.pair === ref.pair ? 5000 : 0) + (f.step === ref.step ? 1000 : 0)
      + (f.mode === ref.mode ? 600 : 0) + (f.variant === ref.variant ? 400 : 0)
      + (f.label && f.label === ref.label ? 100 : 0)
      + (f.step === 'target' ? 12 : 0) + (f.mode === 'material' ? 8 : 0)
      - Math.abs(wrap(f.angle - ref.angle + 180,360)-180);
    return candidates.sort((a,b) => score(b)-score(a))[0];
  }
  function defaults(item) {
    return item.frames[item.defaultIndex] || nearest(item, null);
  }
  function facets(item,axis) {
    const all = [...new Set(item.frames.map(f => f[axis]))];
    if (!titles[axis]) return all;
    return [...new Set([...Object.keys(titles[axis]).filter(k=>all.includes(k)), ...all])];
  }
  function ring(item,f) {
    return item.frames.filter(a => sameLook(a,f)).sort((a,b) => wrap(a.angle,360)-wrap(b.angle,360));
  }
  function candidates(g,f) {
    const refs = (g.pairs.get(f.pair) || []).filter(r => matchCamera(r,f));
    const priority = r => {
      let n = 0;
      if (f.id === r.id) n += 100;
      if (r.mode === f.mode) n += 40;
      if (r.variant === f.variant) n += 20;
      if (r.step === f.step) n += 10;
      if (r.id === 'P00') n += 8;
      if (r.step === 'start' || (f.step === 'start' && r.step === 'target')) n += 7;
      if (r.step === 'target') n += 4;
      if (r.mode === 'material') n += 3;
      if (f.id === r.id && r.mode === f.mode && r.step === f.step && r.variant !== f.variant) n += 30;
      if (f.group === 'poses' && r.id === 'P00' && sameLook(f,r)) n += 100;
      if (f.group === 'rest' && /N01/i.test(r.variant) && r.mode === f.mode) n += 30;
      return n;
    };
    return refs.sort((a,b) => priority(b)-priority(a));
  }
  function reference(g,f,previous) {
    const refs = candidates(g,f);
    if (previous) {
      if (refs.includes(previous)) return previous;
      const same = refs.find(r => previous.id === r.id && sameLook(previous,r));
      if (same) return same;
    }
    return refs[0] || null;
  }
  // Matching pixel aspect is required as well as the same camera ID. The labelled
  // source rasters may have different pixel counts at a common world scale.
  function registered(w,h,sw,sh) {
    return !!(w && h && sw && sh && Math.abs(w/h-sw/sh) <= Math.max(1/h,1/sh)*0.51);
  }
  function encode(f,layout,ref,ruler=false,cut=.5) {
    const p = new URLSearchParams();
    p.set('i',f.i);
    if (layout === 'single') p.set('view','single');
    if (layout !== 'single' && ref) {
      p.set('view',layout);
      p.set('ref',ref.id);
      p.set('n',ref.i);
      if (layout === 'slide') p.set('cut',Math.round(cut*1000));
    }
    if (ruler) p.set('h',1);
    return '#'+encodeURIComponent(f.id)+'?'+p.toString();
  }
  function decode(g,raw) {
    const [encoded,params] = raw.replace(/^#/,'').split('?');
    let id;
    try { id = decodeURIComponent(encoded); } catch { id = ''; }
    const p = new URLSearchParams(params);
    const target = g.byId.get(id) || g.home;
    const f = (p.has('i') && target.frames[+p.get('i')]) || defaults(target);
    const wanted = g.byId.get(p.get('ref'))?.frames[+p.get('n')];
    const ref = reference(g, f, wanted);
    const view = p.get('view') || target.defaultView || 'single';
    const layout = ref && ['pair','slide'].includes(view) ? view : 'single';
    const cut = p.has('cut') && Number.isFinite(+p.get('cut')) ? clamp(+p.get('cut')/1000,.01,.99) : .5;
    return {f,ref,layout,cut,ruler:p.has('h') && !!f.ruler};
  }
  return {groups,modes,steps,wrap,clamp,label,caption,sameLook,matchCamera,normalise,
    nearest,defaults,facets,ring,candidates,reference,registered,encode,decode};
});
