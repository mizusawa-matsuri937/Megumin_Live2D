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
const loaded=async()=>waitFor('document.querySelector("#canvas")?.style.visibility!== "hidden" && document.querySelector("#fault")?.hidden && document.querySelector("#mainLayer img")?.naturalWidth>0');
const main=()=>js('document.getElementById("mainLayer").querySelector("img").getAttribute("src")')
const go=async id=>{await js('location.hash='+JSON.stringify('#'+id));await sleep(200);await loaded();await is('#'+id)}
const key=async k=>{await press(k);await loaded();result.events.push([k,await hash()])}
try {
  result.browser=(await call('Browser.getVersion')).product;
  const {targetId}=await call('Target.createTarget',{url:'about:blank'});
  session=(await call('Target.attachToTarget',{targetId,flatten:true})).sessionId;
  await call('Runtime.enable');await call('Page.enable');await call('Log.enable');await call('Network.enable');
  await viewport(1440,900);await call('Page.navigate',{url:url});await sleep(320);await loaded();
  await is('#T09');await snap('E03-Chrome');
  for(const [w,h]of [[1440,900],[390,844],[1260,790]]){
    await viewport(w,h);await loaded()
    const overflow=await js('document.documentElement.scrollWidth-innerWidth');assert.equal(overflow,0)
    result.layouts.push({w,h,overflow})
  }
  await viewport(1440,900); const src=await main()
  await key('ArrowRight'); assert.notEqual(await main(),src)
  await key('ArrowLeft');assert.equal(await main(),src)
  await drag('#stage',145);await loaded();assert.notEqual(await main(),src);result.events.push(['drag',await hash()])
  const before=await main();await click('#play');await sleep(1570);await click('#play');await loaded()
  assert.notEqual(await main(),before);result.events.push(['orbit',await hash()])
  await click('#actual');await sleep(150);assert((await js('document.getElementById("percent").textContent')).includes('100'))
  const prop=()=>js('document.querySelector("#mainLayer img").getAttribute("style")')
  const init=await prop();await drag('#stage',30,-60);assert.notEqual(await prop(),init);result.events.push(['pan','100%'])
  await click('#fit');await key('m');assert.ok((await main()).includes('clay'))
  await key('j');assert.ok((await main()).includes('rig/'))
  await go('RA');await key('p');assert.ok(await js('document.getElementById("stage").classList.contains("pair")'))
  await key('s');await drag('#divider',-84);const n=+await js('document.getElementById("divider").getAttribute("aria-valuenow")');assert.ok(n<50);result.events.push(['slide',n])
  await key('h');await snap('E03-slide');await key('d')
  await click('#expand');await sleep(350);assert.ok(await js('!!document.fullscreenElement'));await click('#expand');result.events.push(['fullscreen',true])
  await go('A1');await key('[');await key(']');await go('T09')
  result.images=await js(`(async()=>{const urls=[...new Set(E03.items.flatMap(t=>t.frames.flatMap(r=>[r.src,r.thumb].filter(Boolean))))];const bad=[];for (const path of urls){const im=new Image();im.src=path;try{await im.decode();if (!im.naturalWidth)bad.push(path)}catch{bad.push(path)}im.src=''}return {n:urls.length,bad}})()`)
  assert.deepEqual(result.images.bad,[]);result.errors=errors;assert.deepEqual(errors,[])
  result.ok=true;fs.writeFileSync(path.join(dir,'../qa/chrome.json'),JSON.stringify(result,null,2));console.log('PASS',result.browser,result.images.n)
} catch(e){console.log('CHECK',result.events.at(-1),await hash(),await main(),errors.slice(0,2));throw e}
finally {
 session=undefined;if(!done) await call('Browser.close').catch(()=>{});
 for(let i=0;i<30&&!done;i++)await sleep(80)
 if(!done)browser.kill()
 fs.rmSync(profile,{force:true,recursive:true,maxRetries:2})
}
