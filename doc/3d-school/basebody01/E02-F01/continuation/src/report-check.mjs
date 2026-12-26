// Test only the local viewer under a disposable Chrome profile. No user browser tabs or data.
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath,pathToFileURL} from 'node:url';
import {spawn} from 'node:child_process';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
import {setTimeout as sleep} from 'node:timers/promises';
const dir = path.dirname(fileURLToPath(import.meta.url));
const url = pathToFileURL(path.join(dir,'../report.html')).href;
const result = {sample:false,html_sha256:createHash('sha256').update(fs.readFileSync(fileURLToPath(url))).digest('hex'),layouts:[],events:[]};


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

  for(const [w,h] of [[1440,900],[390,844]]) {
    await viewport(w,h);
    await call('Page.navigate',{url});
    await waitFor("document.querySelectorAll('figure img').length>12");
    const r=await js(`(async()=>{
      const ims=[...document.images];
      await Promise.all(ims.map(im=>{im.loading='eager';return im.decode()}));
      return {width:innerWidth,overflow:document.documentElement.scrollWidth-innerWidth,images:ims.length,
        title:document.title,anchors:[...document.querySelectorAll('a[href*="index.html#"]')].map(a=>a.hash)};
    })()`);
    assert.equal(r.overflow,0);
    await snap('report-'+w);
    result.layouts.push(r);
  }
  await call('Page.navigate',{url:pathToFileURL(path.join(dir,'../index.html')).href});
  await waitFor('document.querySelectorAll(".photo img").length===2');
  for(const fragment of [...new Set(result.layouts[0].anchors)]){
    await js('location.hash='+JSON.stringify(fragment));
    await sleep(140);
    await waitFor('location.hash.split("/")[0]==='+JSON.stringify(fragment.split('/')[0]));
    await js('Promise.all([...document.querySelectorAll(".photo img")].map(i=>i.decode())).then(()=>true)');
    result.events.push([fragment,await hash()]);
  }
  assert.deepEqual(errors,[]);
  fs.writeFileSync(path.join(dir,'../qa/report-chrome.json'),JSON.stringify(result,null,2));
  console.log(result.layouts.map(r=>[r.width,r.overflow,r.images]),result.events.length);
} finally {
  session=undefined;
  if(!done) await call('Browser.close').catch(()=>{});
  for(let i=0;i<30 && !done;i++) await sleep(80);
  if(!done) browser.kill();
  fs.rmSync(profile,{force:true,recursive:true,maxRetries:2});
}
