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
const profile = fs.mkdtempSync(path.join(dir,'chrome-'));
const browser = spawn('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',[
  '--headless=new','--remote-debugging-pipe','--user-data-dir='+profile,'--no-first-run','--no-default-browser-check',
  '--disable-background-networking','--disable-component-update','--disable-sync','--disable-extensions','--disable-gpu',
  '--disable-breakpad','--disable-default-apps','--host-resolver-rules=MAP * ~NOTFOUND','about:blank'
],{stdio:['ignore','ignore','ignore','pipe','pipe']});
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
    } else if (msg.method === 'Runtime.exceptionThrown') errors.push(msg.params.exceptionDetails.exception.description);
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
try {
  result.browser = (await call('Browser.getVersion')).product;
  const {targetId}=await call('Target.createTarget',{url:'about:blank'});
  session=(await call('Target.attachToTarget',{targetId,flatten:true})).sessionId;
  await call('Runtime.enable'); await call('Page.enable');
  await viewport(1440,900);
  await call('Page.navigate',{url});
  await sleep(350);
  await waitFor("document.querySelectorAll('.photo img').length===2");
  await is('#front/pair');
  const layout = async (w,h) => {
    await viewport(w,h);
    const status = await js(`({
       overflow: Math.max(document.body.scrollWidth,document.documentElement.scrollWidth)-innerWidth,
       caps:Array.from(document.querySelectorAll('.caption label')).map(n=>n.getBoundingClientRect().right-n.nextElementSibling.getBoundingClientRect().left),
       title:document.querySelector('h1').clientWidth-document.querySelector('h1').scrollWidth,
       a:document.querySelector('.a .photo').getBoundingClientRect().height,
       b:document.querySelector('.b .photo').getBoundingClientRect().height,
       rail: getComputedStyle(document.querySelector('aside')).display
    })`);
    result.layouts.push({w,h,...status});
    assert.equal(status.overflow,0);
    assert.ok(Math.abs(status.a-status.b)<.1);
    assert.equal(status.title,0);
    assert.ok(status.caps.every(x=>x < -2));
    await snap('layout-'+w);
  };
  for (const [w,h] of [[1440,900],[1080,720],[820,690],[390,844],[320,580],[1792,1000]]) await layout(w,h);
  await viewport(1440,900);
  await click('#macro');
  await is('#front/pair/foot');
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
  await snap('wire');
  result.events.push('wire','pair');
  await click('[data-group-id="cand"]');
  await click('[data-candidate="arc"]');
  await is('#cand_front/pair/a-arc');
  await press('x');
  await is('#cand_front/pair/a-color/b-arc');
  await snap('candidates'); result.events.push('candidate','swap');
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
    assert.equal(result.images.png,160);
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
