// Test only the local viewer under a disposable Chrome profile. No user browser tabs or data.
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath,pathToFileURL} from 'node:url';
import {spawn} from 'node:child_process';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
import {setTimeout as sleep} from 'node:timers/promises';
const dir = path.dirname(fileURLToPath(import.meta.url));
const url = pathToFileURL(path.join(dir,'../../index.html')).href;
const result = {sample:false,html_sha256:createHash('sha256').update(fs.readFileSync(fileURLToPath(url))).digest('hex'),layouts:[],events:[]};
const audit = JSON.parse(fs.readFileSync(path.join(dir,'verified.json'),'utf8'));
assert.equal(result.html_sha256,audit.html_sha256,'正式页面与打包校验记录不一致');
result.sample = audit.sample === true;
if (result.sample) assert.ok(dir.includes('/interaction-'),'测试样本只能在独立临时目录运行');
else {
  assert.equal(audit.cycles_png,275);
  assert.equal(audit.png,278);
  assert.equal(audit.counts.r1match,7);
  assert.equal(audit.r1_r2_pairs,111);
  assert.equal(audit.r1match_r2_pairs,7);
  assert.equal(Object.keys(audit.embedded_measurements).length,3);
  assert.equal(Object.keys(audit.r1_measurements).length,3);
  assert.notEqual(audit.r1_model_record_sha256,audit.model_record_sha256);
}
const profile = fs.mkdtempSync(path.join(dir,'chrome-'));
const browser = spawn('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',[
  '--headless=new','--remote-debugging-pipe','--user-data-dir='+profile,'--no-first-run','--no-default-browser-check',
  '--disable-background-networking','--disable-component-update','--disable-sync','--disable-extensions','--disable-gpu',
  '--disable-breakpad','--disable-crash-reporter','--disable-default-apps',
  '--host-resolver-rules=MAP * ~NOTFOUND','about:blank'
],{stdio:['ignore','ignore','ignore','pipe','pipe'],env:{...process.env,TMPDIR:profile}});
let next=0,seq='',session,done=false;
const pending = new Map(), errors = [];
browser.on('exit',()=>{ done=true; for(const fn of pending.values()) fn({error:{message:'Browser closed'}}); });
browser.stdio[4].setEncoding('utf8').on('data',chunk=>{
  seq+=chunk;
  const list = seq.split('\0'); seq = list.pop();
  for (const s of list) {
    if(!s) continue;
    const msg=JSON.parse(s);
    if(msg.id) {
      const fn = pending.get(msg.id);
      pending.delete(msg.id);
      if(fn) fn(msg);
    } else if (msg.method === 'Runtime.exceptionThrown') errors.push(msg.params.exceptionDetails.exception?.description||'JS exception');
    else if (msg.method === 'Log.entryAdded' && msg.params.entry.level==='error') errors.push(msg.params.entry.text);
    else if (msg.method === 'Network.requestWillBeSent' && !/^(file|data):/.test(msg.params.request.url)) errors.push('Nonlocal request');
  }
});
function call(method,params={},sessionId=session) {
  if(done) return Promise.reject(new Error('Chrome exited'));
  return new Promise((resolve,reject)=>{
    const id=++next;
    const timeout=setTimeout(()=>reject(new Error('Timeout: '+method)),90000);
    pending.set(id,({result,error})=>{ clearTimeout(timeout); error?reject(new Error(method+" "+error.message)):resolve(result); });
    browser.stdio[3].write(JSON.stringify({method,params,id,sessionId})+'\0');
  });
}
async function js(expression){
  const obj=await call('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true,userGesture:true});
  if(obj.exceptionDetails) throw new Error(obj.exceptionDetails.exception.description);
  return obj.result.value;
}
async function waitFor(expr){
  for(let t=0;t<120;t++){
    if(await js(expr)) return;
    await sleep(65);
  }
  throw new Error('Timed out: '+expr+'; runtime errors '+errors.join(' '));
}
const select = s=>'document.querySelector('+JSON.stringify(s)+')';
const snap = async name => {
  if(!process.argv.includes('--screenshots')) return;
  await loaded();
  const {data}=await call('Page.captureScreenshot',{format:'png'});
  fs.writeFileSync(path.join(dir,name+'.png'),Buffer.from(data,'base64'));
};
const mouse = (type,x,y,buttons=1) => call('Input.dispatchMouseEvent',{type,x,y,button:'left',buttons,clickCount:1});
async function position(s){
  return js('(()=>{const r='+select(s)+'.getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2]})()');
}
async function click(s){
  const [x,y] = await position(s);
  await mouse('mousePressed',x,y);
  await mouse('mouseReleased',x,y,0);
  await sleep(70);
}
async function drag(s,dx,dy=0){
  const [x,y]=await position(s);
  await mouse('mousePressed',x,y);
  for(let i=1;i<=4;++i) await mouse('mouseMoved',x+i*dx/4,y+i*dy/4);
  await mouse('mouseReleased',x+dx,y+dy,0);
  await sleep(150);
}
async function press(key) {
  for(const type of ['keyDown','keyUp']) await call('Input.dispatchKeyEvent',{type,key});
  await sleep(80);
}
async function viewport(width,height) {
  await call('Emulation.setDeviceMetricsOverride',{width,height,deviceScaleFactor:1,mobile:false});
  await sleep(110);
}
const hash=()=>js('location.hash');
const is=async p=>assert.ok((await hash()).startsWith(p),[p,await hash()].join(' <> '));
const css = (s,prop) => js('getComputedStyle('+select(s)+').'+prop);
const loaded=async()=>waitFor([
  "document.querySelector('#error').hidden",
  "document.querySelector('.b .photo img')?.src===document.querySelector('#pngB').href",
  "(document.querySelector('#frame').dataset.mode==='single'||document.querySelector('.a .photo img')?.src===document.querySelector('#pngA').href)"
].join(' && '));
async function pairing(a,b) {
  await loaded();
  assert.deepEqual(await js('[...document.querySelectorAll("#captions select")].map(s=>s.value)'),[a,b]);
}
// Executed inside the page. Confirm the displayed files after navigation and button presses.
async function verifyPairs(group) {
  const $ = s => document.querySelector(s);
  const data = JSON.parse($('#data').textContent);
  const list = data.shots.filter(s=>s.group===group);
  let pairs = 0, matches = 0;
  const next = () => new Promise(done=>requestAnimationFrame(done));
  async function until(condition,what) {
    for (let n=0;n<300;n++) {
      if (condition()) return;
      await next();
    }
    throw new Error('No UI response for '+what);
  }
  async function check(left,right) {
    await until(()=>['a','b'].every((side,i)=>{
      const node = $('.'+side+' .photo img');
      return node && node.getAttribute('src')===[left,right][i] && node.complete && node.naturalWidth;
    }),left+' vs '+right);
    const [a,b] = ['a','b'].map(side=>$('.'+side+' .photo').getBoundingClientRect());
    if (Math.abs(a.width-b.width)>.1 || Math.abs(a.height-b.height)>.1 || !a.width || !a.height)
      throw new Error('Mismatched frame '+right);
  }
  for(const s of list) {
    location.hash = '#'+s.id+'/pair';
    await until(()=>$('.thumb[aria-current=true]')?.dataset.id===s.id && $('#selectB').value==='color',s.id);
    const name = s.id.replace(/^cand_/,'')+'.png';
    if(group==='cand') {
      await check('review/r1match/'+name,'review/color/'+name);
      matches++;
    }
    for(const pass of ['color','clay','wire']) {
      const wireView = ['top.png','dorsal.png','sweep.png','stride.png','ankle.png'].includes(name);
      if(pass==='wire' && !wireView) continue;
      $('[data-pass="'+pass+'"]').click();
      $('#revisions').click();
      if(group==='cand' && pass==='color') $('[data-candidate="r1"]').click();
      await check('../review/'+pass+'/'+name,'review/'+pass+'/'+name);
      pairs++;
    }
  }
  return {group,entries:list.length,pairs,matches};
}
try {
  result.browser = (await call('Browser.getVersion')).product;
  const {targetId}=await call('Target.createTarget',{url:'about:blank'});
  session=(await call('Target.attachToTarget',{targetId,flatten:true})).sessionId;
  await call('Runtime.enable'); await call('Page.enable'); await call('Log.enable'); await call('Network.enable');
  await viewport(1440,900);
  await call('Page.navigate',{url});
  await sleep(350);
  await waitFor("document.querySelectorAll('.photo img').length===2");
  await is('#front/pair');
  await pairing('ref','color');
  result.links=await js('[...document.querySelectorAll("a[href]")].map(a=>a.getAttribute("href"))');
  for (const target of ['../../foot-review/F01.png','../../E02/index.html','../index.html#front/single/color',
    'report.html','model/Megumin_BaseBody_E02_F01_R2.blend','../input/front.png','review/color/front.png'])
    assert.ok(result.links.includes(target),'缺少链接 '+target);
  assert.ok(await js('["priorRow","priorEdge","rowError","edgeError"].every(id=>/^\\d+\\.\\d{3}$/.test(document.getElementById(id).textContent))'));
  result.events.push('links','R1 and R2 measurements');
  const layout = async (w,h) => {
    await viewport(w,h);
    const status = await js(`({
       overflow: Math.max(document.body.scrollWidth,document.documentElement.scrollWidth)-innerWidth,
       caps:Array.from(document.querySelectorAll('.caption label')).map(n=>n.getBoundingClientRect().right-n.nextElementSibling.getBoundingClientRect().left),
       title:document.querySelector('h1').clientWidth-document.querySelector('h1').scrollWidth,
       a:document.querySelector('.a .photo').getBoundingClientRect().height,
       b:document.querySelector('.b .photo').getBoundingClientRect().height,
       rail: getComputedStyle(document.querySelector('aside')).display,
       toolbar:[...document.querySelectorAll('.bar,footer,#captions')].map(e=>e.scrollWidth-e.clientWidth),
       buttons:[...document.querySelectorAll('#passes,#compare,#modes')].map(e=>e.getBoundingClientRect()).sort((a,b)=>a.x-b.x).every((r,i,all)=>i===0||all[i-1].right<=r.left+.01)
    })`);
    result.layouts.push({w,h,...status});
    assert.equal(status.overflow,0);
    assert.ok(Math.abs(status.a-status.b)<.1);
    assert.equal(status.title,0);
    assert.ok(status.caps.every(x=>x < -2));
    assert.ok(status.toolbar.every(x=>x===0),JSON.stringify(status));
    assert.ok(status.buttons,JSON.stringify(status));
    await snap('layout-'+w);
  };
  for (const [w,h] of [[1440,900],[1080,720],[820,690],[390,844],[320,580],[1792,1000]]) await layout(w,h);
  await viewport(1440,900);
  await click('#revisions'); await pairing('r1','color'); await is('#front/pair/a-r1');
  await snap('revisions');
  await click('#referencePair'); await pairing('ref','color');
  result.events.push('compare revisions','return to F01');
  await click('#macro');
  await is('#front/pair/foot');
  assert.equal(await js("document.querySelector('.r1Gallery').getAttribute('href')"),'../index.html#front/single/color/foot');
  await snap('focused');
  await click('[data-id="inner"]');
  await is('#inner/pair/foot');
  await snap('focused-inner');
  await press('z'); await is('#inner/pair');
  await click('[data-id="front"]');
  assert.ok((await js('document.querySelector("#pngA").href')).endsWith('input/front.png'));
  await click('#method');
  assert.ok(await js('document.querySelector("#details").open && !document.querySelector("#detailsMethod").hidden'));
  await click('#details .close');
  result.events.push('foot focus','thumbnail click','measurement','PNG link');
  await click('[data-mode="slide"]'); await is('#front/slide');
  await drag('#seam',-180);
  assert.ok((await js('Number(document.querySelector("#seam").getAttribute("aria-valuenow"))'))<45);
  result.events.push('slide');
  await click('#guide'); assert.equal(await css('.contour','display'),'block');
  result.events.push('outline');
  await click('[data-pass="clay"]'); await is('#front/slide/b-clay');
  await press('c'); await pairing('r1clay','clay'); await is('#front/slide/a-r1clay/b-clay/guide/p');
  await press('g'); await pairing('ref','clay'); await is('#front/slide/b-clay/guide/p');
  result.events.push('C/G clay with seam and outline');
  await press('ArrowRight'); await is('#inner/slide/b-clay');
  await snap('alignment'); result.events.push('clay','arrows');
  await press('1');
  assert.equal(await js('document.querySelector("#percent").textContent'),'100%');
  const initial=await css('.photo','top');
  await drag('#stage',-120,-105);
  assert.notEqual(await css('.photo','top'),initial);
  await press('0');
  result.events.push('actual','pan','fit');
  const [x,y]=await position('#stage');
  const before=await js('document.querySelector("#percent").textContent');
  await call('Input.dispatchMouseEvent',{type:'mouseWheel',x,y,deltaX:0,deltaY:-125});
  await sleep(120);
  assert.notEqual(await js('document.querySelector("#percent").textContent'),before);
  await press('0');
  result.events.push('wheel');
  await click('#play');
  await sleep(880);
  await is('#orbit_');
  const turn=await hash();
  await sleep(520);
  assert.notEqual(await hash(),turn);
  await click('#play');
  const start=await hash();
  await drag('#stage',-52);
  assert.notEqual(await hash(),start);
  result.events.push('auto orbit','drag orbit');
  await click('[data-group-id="detail"]');
  await click('[data-pass="wire"]'); await is('#sweep/single/b-wire');
  await press('p'); await is('#sweep/pair');
  await click('#revisions'); await pairing('r1wire','wire');
  await snap('wire');
  result.events.push('wire','pair');
  await click('[data-group-id="cand"]');
  await pairing('r1match','color'); await snap('matched');
  await click('[data-candidate="r1"]'); await pairing('r1','color');
  await click('[data-candidate="r1match"]'); await pairing('r1match','color');
  await press('ArrowRight'); await pairing('r1match','color');
  await snap('matched-inner');
  await press('ArrowRight'); await press('z'); await pairing('r1match','color');
  await snap('matched-back');
  await press('z'); await press('ArrowLeft');
  await press('ArrowLeft');
  for (const k of ['raw','fit','curve']) {
    await click('[data-candidate="'+k+'"]'); await pairing(k,'color');
  }
  result.events.push('relight','R1 original','raw','fit','curve');
  await click('[data-candidate="arc"]');
  await is('#cand_front/pair/a-arc');
  await press('x');
  await is('#cand_front/pair/a-color/b-arc');
  await snap('candidates'); result.events.push('candidate','swap');
  await js("location.hash='#cand_dorsal/slide/a-arc/b-curve'");
  await waitFor('document.querySelector("#selectB").value==="curve"');
  await pairing('arc','curve');
  await click('#revisions'); await pairing('r1match','color');
  await click('[data-mode="pair"]'); await snap('matched-dorsal');
  await js("location.hash='#bare_front/pair/e02'");
  await waitFor('document.querySelector("#selectA").value==="e02"');
  await pairing('e02','color');
  result.events.push('old candidate anchor','E02');
  await js("location.hash='#top/pair/r1wire/wire'");
  await waitFor('document.querySelector("#selectA").value==="r1wire"');
  await pairing('r1wire','wire');
  result.wireToolbarWidths=[];
  for (const width of [320,375,466,631,1101,1251]) {
    await viewport(width,720);
    const clear = await js('document.querySelector(".bar").scrollWidth===document.querySelector(".bar").clientWidth && [...document.querySelectorAll("#passes,#compare,#modes")].map(e=>e.getBoundingClientRect()).sort((a,b)=>a.x-b.x).every((r,i,all)=>i===0 || all[i-1].right<=r.left+.01)');
    assert.ok(clear,'线框工具栏重叠 '+width);
    result.wireToolbarWidths.push(width);
  }
  await viewport(1440,900);
  await js("location.hash='#front/single/r1'");
  await waitFor('document.querySelector("#selectB").value==="r1"');
  await loaded();
  assert.equal(await js('document.querySelector(".b img").getAttribute("src")'),'../review/color/front.png');
  await js('(()=>{const s=document.querySelector("#selectB");s.value="color";s.dispatchEvent(new Event("change"));})()');
  await loaded();
  assert.equal(await js('document.querySelector(".b img").getAttribute("src")'),'review/color/front.png');
  result.events.push('R1 wire anchor','R1 single','version select');
  await js("location.hash='#legs_front/pair/boots'");
  await sleep(180);
  await is('#legs_front/pair/a-boots');
  await snap('legs'); result.events.push('anchor','outfit');
  await press('i');
  assert.ok(await js('document.querySelector("#details").open'));
  await click('#details .close'); result.events.push('info');
  await click('#full');
  await waitFor('document.body.classList.contains("immersive")');
  result.fullscreen=await js('Boolean(document.fullscreenElement)');
  await click('#full'); await waitFor('!document.body.classList.contains("immersive")');
  result.events.push('fullscreen');
  await viewport(390,844);
  await click('#toggle');
  assert.equal(await css('aside','display'),'flex');
  await click('#dismiss');
  assert.equal(await css('aside','display'),'none');
  result.events.push('drawer');
  await viewport(1440,900);
  await click('#home');
  await is('#front/pair');
  result.revisionChecks=[];
  for (const group of ['ref','ring','detail','cand','body'])
    result.revisionChecks.push(await js('('+verifyPairs.toString()+')('+JSON.stringify(group)+')'));
  assert.equal(result.revisionChecks.reduce((n,g)=>n+g.entries,0),60);
  assert.equal(result.revisionChecks.reduce((n,g)=>n+g.matches,0),7);
  // 111 distinct R1/R2 pass pairs plus 18 repeat visits through the candidate tab.
  assert.equal(result.revisionChecks.reduce((n,g)=>n+g.pairs,0),129);
  await click('#home'); await loaded();
  {
    result.images = await js(`(async()=>{
      const d=JSON.parse(document.querySelector('#data').textContent);
      const out={png:0,thumb:0,entries:d.shots.length,error:[]};
      for(const [src,[w,h]] of Object.entries(d.sizes)) {
        const image=new Image();
        image.src=src;
        try { await image.decode(); if(image.naturalWidth!==w || image.naturalHeight!==h) throw 1; out.png++; }
        catch {out.error.push(src);}
      }
      for (const src of Object.values(d.thumbnails)) {
        const im = new Image(); im.src=src; await im.decode(); out.thumb++;
      }
      return out;
    })()`);
    assert.deepEqual(result.images.error,[]);
    assert.equal(result.images.png,278);
    assert.equal(result.images.thumb,53);
    assert.equal(result.images.entries,60);
  }
  result.errors=errors;
  assert.deepEqual(errors,[]);
  console.log(JSON.stringify(result,null,2));
  fs.writeFileSync(path.join(dir,'chrome.json'),JSON.stringify(result,null,2)+'\n');
} finally {
  session=undefined;
  if(!done) await call('Browser.close').catch(()=>{});
  for(let i=0;i<30 && !done;i++) await sleep(80);
  if(!done) browser.kill();
  fs.rmSync(profile,{force:true,recursive:true,maxRetries:2});
}
