// Test only the local viewer under a disposable Chrome profile. No user browser tabs or data.
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath,pathToFileURL} from 'node:url';
import {spawn} from 'node:child_process';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
import {setTimeout as sleep} from 'node:timers/promises';
const dir = path.dirname(fileURLToPath(import.meta.url));
const url = pathToFileURL(path.join(dir,'../index.html')).href;
const result = {sample:false,html_sha256:createHash('sha256').update(fs.readFileSync(fileURLToPath(url))).digest('hex'),layouts:[],events:[]};
const profile = fs.mkdtempSync(path.join(dir,'../work/chrome-'));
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
  fs.writeFileSync(path.join(dir,'../qa',name+'.png'),Buffer.from(data,'base64'));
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
const preview=process.argv.includes('--preview');
const loaded=async()=>waitFor('document.querySelector("#stage")?.getAttribute("aria-busy")==="false" && document.querySelector("#error")?.hidden && document.querySelector("#panels img")?.naturalWidth>0');
const photos=()=>js('[...document.querySelectorAll("#panels img")].map(i=>decodeURI(i.getAttribute("src")).split("/review/").pop())');
async function go(h){
  await js('location.hash='+JSON.stringify(h));
  await sleep(80);await loaded();await is('#'+h.split('/')[0]);
}
async function act(key,expected,description){
  await press(key);await loaded();if(expected)await is('#'+expected);
  result.events.push([description||key,await hash()]);
}
async function auditLayout() {
  const state=await js(`(()=>{
    const controls=[...document.querySelectorAll('.bar button, .foot button,.actions a')].map(o=>o.getBoundingClientRect()).filter(o=>o.width>0&&o.height>0);
    const overlap=controls.filter((r,i)=>controls.slice(i+1).some(p=>Math.min(p.right,r.right)-Math.max(p.left,r.left)>1 && Math.min(p.bottom,r.bottom)-Math.max(p.top,r.top)>1)).length;
    return {w:innerWidth,h:innerHeight,overlap,overflow:document.documentElement.scrollWidth-innerWidth,
    size:[...document.querySelectorAll('#panels .pane')].map(o=>[o.clientWidth,o.clientHeight]),error:!document.getElementById('error').hidden};
  })()`);
  assert.equal(state.overflow,0);assert.equal(state.overlap,0);assert.equal(state.error,false);
  assert.ok(state.size.every(([w,h])=>w>80&&h>80));result.layouts.push(state);
}
try {
  result.sample=preview;result.browser=(await call('Browser.getVersion')).product;
  const {targetId}=await call('Target.createTarget',{url:'about:blank'});
  session=(await call('Target.attachToTarget',{targetId,flatten:true})).sessionId;
  await call('Runtime.enable');await call('Page.enable');await call('Log.enable');await call('Network.enable');
  await viewport(1440,900);await call('Page.navigate',{url:url});await sleep(320);await loaded();
  result.catalog=await js('E02.shots.length');result.views=await js('E02.ready');
  const primary=await photos();assert.equal(primary.length,2);assert.ok(primary[0].endsWith('before/r120.png')&&primary[1].endsWith('after/r120.png'));
  await is('#neck_r120/pair');
  for(const [w,h] of [[1440,900],[1770,995],[1080,770],[820,780],[390,844],[320,665]]){
    await viewport(w,h);await loaded();await auditLayout();if([1440,390].includes(w))await snap('layout-'+w);
  }
  await viewport(1440,900);
  await act('m','neck_r120/pair/clay');await snap('neck-clay');
  await act('m','neck_r120/pair');await act('s','neck_r120/slide');
  await drag('.divider',-147);
  result.neckSlide=Number(await js('document.querySelector(".divider").getAttribute("aria-valuenow")'));
  assert.ok(result.neckSlide<49&&result.neckSlide>0);await snap('neck-slide');
  await press('ArrowRight');
  assert.ok(Number(await js('document.querySelector(".divider").getAttribute("aria-valuenow")'))>result.neckSlide);
  await is('#neck_r120/slide');
  await click('#next');await loaded();await is('#neck_r135/slide');
  await act('ArrowLeft','neck_r120/slide');
  await act('d','neck_r120/single');await snap('neck-single');
  await act('p','neck_r120/pair');await go('neck_l120/pair');
  await act('Home','neck_r120/pair');
  if(!preview) {
  await go('front/pair');
  const front=await photos();assert.equal(front.length,2);assert.ok(front[0].endsWith('shoe/front.png')&&front[1].endsWith('bare/front.png'));
  await act('d','front/single');await act('1','front/single','native');
  await drag('#panels .viewport',37,-170);
  const transform=()=>js('document.querySelector("#panels img").style.transform');
  const prior=await transform();
  await act('q','shoe_front/single','wear');
  assert.ok((await photos())[0].endsWith('shoe/front.png'));assert.equal(prior,await transform());
  await act('q','front/single','unwear');assert.equal(prior,await transform());
  await act('0','front/single','fit');
  await act('p','front/pair');await act('h','front/pair/ruler');
  await act('j','front/pair/ruler/joints');await snap('skeleton');
  await act('s','front/slide');await drag('.divider',-113);
  const cut=await js('document.querySelector(".divider").getAttribute("aria-valuenow")');
  assert.ok(Number(cut)>0&&Number(cut)<50,cut);result.slider=cut;
  await act('h','front/slide/joints');await act('j','front/slide');
  await go('l45/pair');await click('#wear');await loaded();await is('#shoe_l45/single');
  await act('q','l45/single');await act('p','l45/pair');
  await snap('comparison');
  await act('ArrowRight');await act('ArrowLeft','l45/pair');
  await go('shoe_front/pair');await act('v','shoe_front/pair/alt');
  assert.ok((await photos())[0].includes('color/front.png'));await snap('school');
  await act('v','shoe_front/pair');await act('d','shoe_front/single');
  const initial=await hash();await drag('.viewport',168);await loaded();assert.notEqual(initial,await hash());
  result.events.push(['drag',await hash()]);
  await go('shoe_front/single');await press('a');await sleep(1250);await press('a');await loaded();
  assert.ok(!(await hash()).startsWith('#shoe_front/'));result.events.push(['orbit',await hash()]);
  await go('prev_l90/slide');await snap('old-side');
  await act('i');assert.ok(await js('document.querySelector("#information").open'));await js('document.querySelector("#information").close()');
  await click('#expand');await waitFor('!!document.fullscreenElement');result.fullscreen=true;await js('document.exitFullscreen()');
  await go('front/pair');
    assert.equal(result.catalog,104);assert.equal(result.views,114);
    await act('m','front/pair/clay');await act('ArrowRight','r45/pair/clay');await snap('clay');
    await act('m','r45/pair');await act('b','r45/pair/surface');await act('b','r45/pair');
    await go('legs/pair');await snap('legs');await go('ankle/slide');await act('m','ankle/slide/clay');
    await go('neckR/pair');await go('nape/slide');await go('neckL/pair');await go('wristR/single');await go('court/pair');
    result.routes=await js(`(async()=>{
      const pause=ms=>new Promise(r=>setTimeout(r,ms));
      const check=async(s,clay,alt)=>{
        const target='#'+s.id+'/pair'+(alt?'/alt':'')+(clay?'/clay':'');
        location.hash=target;
        const match=[alt?(clay?s.compareAltClay:s.compareAlt):(clay?s.compareClay:s.compare),clay?s.clay:s.color].map(x=>new URL(x,location.href).href);
        for(let i=0;i<320;i++){
          await pause(12);
          const imgs=[...document.querySelectorAll('#panels img')];
          if(location.hash===target&&imgs.length===2&&imgs.every((im,n)=>im.naturalWidth>0&&im.src===match[n])&&document.querySelector('#stage').getAttribute('aria-busy')==='false')return;
        }
        throw Error('Route '+target+' failed at '+location.hash);
      };
      let count=0;
      for(const shot of E02.shots)for(const clay of (shot.clay?[false,true]:[false]))for(const alt of(shot.compareAlt?[false,true]:[false])){
        await check(shot,clay,alt);count++;
      }
      return count;
    })()`);
    result.links=await js('[...document.querySelectorAll("a[href]")].map(a=>a.getAttribute("href"))');
    await call('Page.navigate',{url:pathToFileURL(path.join(dir,'../qa/resources.html')).href});
    await sleep(200);
    result.images=await js(`(async()=>{for(let i=0;i<500;i++){await new Promise(r=>setTimeout(r,75));if(document.querySelector('#state')?.dataset.done)return {summary:document.querySelector('#state').textContent,fail:document.querySelectorAll('li').length}}throw Error('resource check timeout')})()`);
    assert.equal(result.images.fail,0);
    await call('Page.navigate',{url:pathToFileURL(path.join(dir,'../report.html')).href});
    await sleep(240);
    result.report=[];
    for(const [w,h]of [[1440,900],[390,844]]){
      await viewport(w,h);
      const layout=await js(`(async()=>{await Promise.all([...document.images].map(i=>i.decode()));return [innerWidth,document.documentElement.scrollWidth-innerWidth,document.images.length]})()`);
      assert.equal(layout[1],0);assert.ok(layout[2]>=4);result.report.push(layout);
    }
  }
  result.errors=errors;assert.deepEqual(errors,[]);
  fs.writeFileSync(path.join(dir,'../qa/',preview?'preview.json':'chrome.json'),JSON.stringify(result,null,2));
  console.log('PASS',result.browser,result.catalog,result.views,result.events.length,result.routes,result.images);
} finally {
  session=undefined;
  if(!done) await call('Browser.close').catch(()=>{});
  for(let i=0;i<30 && !done;i++) await sleep(80);
  if(!done) browser.kill();
  fs.rmSync(profile,{force:true,recursive:true,maxRetries:2});
}
