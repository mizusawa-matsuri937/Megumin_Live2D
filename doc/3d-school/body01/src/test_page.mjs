// Offline contract tests for this page. No browser profile or network access.
import fs from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert/strict';
const file=new URL('../review/index.html', import.meta.url);
const page=fs.readFileSync(file,'utf8');
const linked=(url)=>assert.ok(fs.existsSync(new URL(url,file)),url);
for(const [,url] of page.matchAll(/(?:src|href)="([^"]+)"/g))linked(url);
class Element {
  constructor() {
    this.children=[];this.style={};this.attributes={};this.handlers={};this.className='';
    this.checked=false;this.classList={toggle:(value,add)=>this.className=add?value:''};
  }
  addEventListener(method,fn){this.handlers[method]=fn}
  append(el){this.children.push(el)}
  setAttribute(k,v){this.attributes[k]=String(v)}
  getAttribute(k){return k==='src'?this.src:this.attributes[k]}
  querySelector(selector){assert.equal(selector,'.photo');return this.photo??=new Element()}
}
const els=Object.fromEntries([...page.matchAll(/id="([^"]+)"/g)].map(([,k])=>[k,new Element()]));
const win=new Element();
const doc={getElementById:k=>els[k],createElement:t=>new Element()};
vm.runInNewContext(page.split('<script>')[1].split('</script>')[0],{window:win,document:doc});
const keys=k=>win.handlers.keydown({key:k,preventDefault(){},target:{tagName:'BODY'}});
assert.equal(els.views.children.length,9);
assert.equal(els.official.hidden,true);
assert.equal(els.figA.photo.children.length,9);
assert.equal(els.figB.photo.children.length,9);
els.base.checked=true;els.base.onchange();assert.equal(els.official.hidden,false);
els.lines.checked=true;els.lines.onchange();assert.match(els.stage.className,/showlines/);
els.zoom.checked=true;els.zoom.onchange();assert.match(els.stage.className,/large/);
const names=['front','m45','m90','back','p90','p45','throat','turn','side'];
for (const [idx,button] of els.views.children.entries()){
  button.onclick();assert.equal(button.attributes['aria-pressed'],'true');
  assert.equal(els.official.hidden,idx!==0);
  assert.equal(els.lines.disabled,idx>=6);
  for (const style of ['A','B']){
    const p=els['img'+style].src;
    linked(p);assert.equal(p,'D02_Scale_AB/'+style+'_'+names[idx]+'.png');assert.equal(els['link'+style].href,p);
    els['mode'+style].onclick();
    assert.equal(els['fig'+style].className,'');assert.equal(els.official.hidden,true);
    keys(' ');assert.equal(els['fig'+style].className,'off');els.stage.onclick();
    assert.equal(els['fig'+style].className,'');
    keys('0');assert.equal(els.modeBoth.attributes['aria-pressed'],'true');
  }
}
keys('ArrowRight');assert.match(els.imgA.src,/A_front.png/);
keys('ArrowLeft');assert.match(els.imgB.src,/B_side.png/);
keys('a');assert.equal(els.figB.className,'off');keys('B');assert.equal(els.figA.className,'off');
console.log('PASS | 9 views × A/B | links, keys, original, guide lines and zoom classes. DOM stub only.');
