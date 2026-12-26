/* Node-only UI state tests. This fake DOM draws no images and creates no gallery files. */
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const Model = require('./art/gallery.js');
const read = s => fs.readFileSync(path.join(__dirname,s),'utf8');
const source = read('index.html');
const ids = [...source.matchAll(/<([\w-]+)[^>]*\sid="([^"]+)"[^>]*>/g)];
const duplicates=ids.map(m=>m[2]).filter((v,i,a)=>a.indexOf(v)!==i);
assert.deepEqual(duplicates, []);
for (const [,id] of read('art/review.js').matchAll(/\$\('([\w-]+)'\)/g)) assert(ids.some(m=>m[2]===id),id);
for (const [,ref] of source.matchAll(/<use href="#([^"]+)"/g)) assert(ids.some(m=>m[2]===ref),ref);
const modes=['material','clay','rig'];
const groups=['P00','P01','P09'].map(id=>({
  id, title:id, group:'poses',
  frames:['target','mid','start','return'].flatMap(step=>[0,45,90,-45].flatMap(angle=>modes.map(mode=>({
    src:[id,step,angle,mode].join('_'), mode,step,angle, pair:'test'+angle,
    ruler:{zTop:1.22,zBottom:-.04,sole:.018}
  }))))
}));
groups.push({id:'diagnosis',title:'test',group:'compare',defaultView:'pair',frames:[
  {src:'one',variant:'原始',pair:'fixed'}, {src:'two',variant:'改良',pair:'fixed'},
  {src:'three',variant:'原始',mode:'clay',pair:'fixed'}, {src:'four',variant:'改良',mode:'clay',pair:'fixed'}
]});
groups.push({id:'技 术',title:'test',group:'tech',frames:[{src:'five',mode:'section'}]});
const data = {items:groups};
const gallery=Model.normalise(data);
assert.equal(gallery.home.id,'P09');
assert.equal(Model.reference(gallery,Model.defaults(gallery.home)).id,'P00');
assert.deepEqual(Model.ring(gallery.home,Model.defaults(gallery.home)).map(f=>f.angle),[0,45,90,-45]);
assert.equal(Model.decode(gallery,'#%zz').f.id,'P09');
assert.equal(Model.decode(gallery,'#diagnosis').layout,'pair');
assert.equal(Model.decode(gallery,'#diagnosis?view=single').layout,'single');
assert.equal(Model.decode(gallery,'#%E6%8A%80%20%E6%9C%AF?view=slide').layout,'single');
assert.equal(Model.registered(720,1280,1440,2560),true);
assert.equal(Model.registered(720,1280,1400,2560),false);
let tested=0;
for (const item of gallery.items) for (const f of item.frames) {
  for (const axis of ['step','mode','variant']) {
    for (const value of Model.facets(item,axis)) {
      const result=Model.nearest(item,f,axis,value);
      assert.equal(result[axis],value); assert.equal(result.pair,f.pair);
    }
  }
  for (const ref of Model.candidates(gallery,f)) for (const view of ['pair','slide']) {
    const result=Model.decode(gallery,Model.encode(f,view,ref,!!f.ruler,.267));
    assert.equal(result.f,f); assert.equal(result.ref,ref); assert.equal(result.layout,view);
    if (view==='slide') assert.equal(result.cut,.267);
    tested++;
  }
}
class Fake {
  constructor(tag='div') {
    this.tagName=tag.toUpperCase();this.attributes={};this.dataset={};this.listeners={};this.children=[];
    this.style={setProperty:(k,v)=>{this.style[k]=v;}};
    this.classes=new Set();
    this.classList={contains:k=>this.classes.has(k), remove:k=>this.classes.delete(k), add:k=>this.classes.add(k),
      toggle:(k,b)=>b ? this.classes.add(k) : this.classes.delete(k)};
    this.clientWidth=880; this.clientHeight=660; this.scrollTop=0;this.scrollLeft=0;
    this.nodes={};this.hidden=false;this.textContent='';
  }
  append(...items){ for(const child of items) {
    if (typeof child==='string') continue;
    if (this.children.length) this.children.at(-1).nextElementSibling=child;
    child.parent=this; this.children.push(child);
  }}
  add(child){this.append(child);}
  prepend(child){this.children.unshift(child);}
  replaceChildren(...items){this.children=[];this.append(...items);}
  addEventListener(k,fn){(this.listeners[k]??=[]).push(fn);}
  dispatch(k,params={}) {
    const e={target:this,preventDefault(){this.defaultPrevented=true;},...params};
    for (const fn of this.listeners[k] || []) fn(e);
    if (this['on'+k]) this['on'+k](e);
  }
  click(){if(!this.disabled) this.dispatch('click');}
  querySelector(name){return this.nodes[name]??=new Fake(name);}
  setAttribute(k,v){this.attributes[k]=v;}
  getAttribute(k){return this.attributes[k];}
  getBoundingClientRect(){return {top:0,left:0,width:this.clientWidth,height:this.clientHeight,bottom:this.clientHeight,right:this.clientWidth};}
  showModal(){this.open=true;}
  close(){this.open=false;}
  contains(v){return v===this || this.children.includes(v);}
  setPointerCapture(){}
  closest(selector){return selector==='.pane' && this.classes.has('pane') || selector==='#'+this.id ? this : null;}
}
const els = new Map();
for (const [text,tag,id] of ids) {
  const e=new Fake(tag);e.id=id;e.hidden=/\bhidden\b/.test(text);
  if (/\bclass="pane"/.test(text))e.classes.add('pane');
  for(const [,key,value] of text.matchAll(/([\w-]+)="([^"]+)"/g))e.setAttribute(key,value);
  els.set(id,e);
}
const el=id=>els.get(id);
for(const key of ['single','pair','slide']) {
  const b=new Fake('button');b.dataset.view=key;el('layouts').append(b);
}
class Photo extends Fake{
  constructor(){super('img'); this.naturalWidth=1440;this.naturalHeight=2560;}
  set src(v){this.path=v;queueMicrotask(()=>this.onload());}
}
const win=new Fake('window'), doc=new Fake('document'), url={hash:''};
win.E03Gallery=Model;win.E03=data;
doc.getElementById=el;doc.createElement=(tag)=>new Fake(tag);
doc.elementFromPoint=()=>el('mainPane');
el('app').requestFullscreen=async()=>{doc.fullscreenElement=el('app');doc.dispatch('fullscreenchange');};
doc.exitFullscreen=async()=>{doc.fullscreenElement=null;doc.dispatch('fullscreenchange');};
const timers=new Map();let timer=0;
const ctx = {
  window:win,document:doc,location:url,history:{replaceState(_a,_b,hash){url.hash=hash;}},
  Image:Photo, Option:class extends Fake{constructor(text,value){super('option');this.textContent=text;this.value=value;}},
  matchMedia:()=>new Fake('media'),ResizeObserver:class{observe(){}},
  setTimeout(fn,ms){timers.set(++timer,{fn,ms});return timer;},clearTimeout(id){timers.delete(id);},
  performance, console
};
vm.runInNewContext(read('art/review.js'),ctx);
const idle = ()=>new Promise(resolve=>setImmediate(resolve));
const state = ()=>Model.decode(gallery,url.hash);
async function key(key){win.dispatch('keydown',{key});await idle();}
async function click(id){el(id).click();await idle();}
const img = ()=>el('mainLayer').children[0];
function drag(target,x1,x2,y1=200,y2=200) {
  const pane=el(target), stage=el('stage');
  for(const [k,x,y] of [['pointerdown',x1,y1],['pointermove',x2,y2],['pointerup',x2,y2]]) {
    stage.dispatch(k,{target:pane,button:0,pointerId:1,clientX:x,clientY:y});
  }
}
(async()=>{
  await idle();
  assert.equal(state().f.id,'P09');assert.equal(el('groups').children.length,8);
  assert.equal(img().path,'P09_target_0_material');
  assert.equal(el('percent').textContent,'26%');
  await key('ArrowRight');assert.equal(state().f.angle,45);
  await key('ArrowLeft');assert.equal(state().f.angle,0);
  await key('ArrowUp');assert.equal(state().f.id,'P01');
  await key('ArrowDown');assert.equal(state().f.id,'P09');
  await key('s');assert.equal(state().layout,'slide');assert.equal(state().ref.id,'P00');
  drag('divider',440,660);await idle();assert.equal(state().cut,.75);
  await key('b');assert.equal(state().f.id,'P00');assert.equal(state().ref.id,'P09');
  await key('b');await key('m');assert.equal(state().f.mode,'clay');assert.equal(state().ref.mode,'clay');
  await key('j');assert.equal(state().f.mode,'rig');await key('j');assert.equal(state().f.mode,'material');
  await key('p');assert.equal(state().layout,'pair');await key('d');assert.equal(state().layout,'single');
  await key('h');assert.equal(state().ruler,true);
  await key(']');assert.equal(state().f.step,'return');await key('[');assert.equal(state().f.step,'target');
  drag('mainPane',350,445);await idle();assert.equal(state().f.angle,45);
  await click('actual');assert.equal(img().style.width,'1440px');
  const before=img().style.transform;
  drag('mainPane',350,400);await idle();assert.notEqual(img().style.transform,before);
  await click('fit');assert.equal(img().style.height,'660px');
  el('stage').dispatch('wheel',{target:el('mainPane'),deltaY:-130,clientX:440,clientY:330});
  assert(parseFloat(img().style.height)>660);
  await click('fit');await click('play');
  const run=[...timers.values()].find(t=>t.ms>350);assert(run);run.fn();await idle();
  assert.equal(state().f.angle,90);await click('play');
  await click('expand');assert.equal(el('app').classes.has('focus'),true);
  await click('expand');assert.equal(el('app').classes.has('focus'),false);
  await click('help');assert(el('popup').open);await click('dismiss');assert(!el('popup').open);
  await click('details');assert.equal(el('info').hidden,false);await click('dismiss');
  el('groups').children.find(b=>b.dataset.group==='compare').click();await idle();
  assert.equal(state().layout,'pair');assert.equal(state().ref.variant,'改良');
  await key('q');assert.equal(state().f.variant,'改良');
  await key('m');assert.equal(state().ref.mode,'clay');
  el('groups').children.find(b=>b.dataset.group==='tech').click();await idle();
  assert.equal(state().layout,'single');assert(el('layouts').children[1].disabled);
  await click('home');assert.equal(state().f.id,'P09');
  console.log(JSON.stringify({status:'ok',scope:'Node synthetic in-memory DOM only, no browser rendering or images',routeRoundTrips:tested,
    controls:['home','categories','arrows','pair','slide','single','divider','swap','material','clay','rig','ruler','step','orbit drag','native pixels','pan','fit','wheel zoom','orbit timer','fullscreen event','help','details','variant']},null,2));
})().catch(e=>{console.error(e);process.exitCode=1;});
