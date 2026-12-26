// Controlled Chrome test using a fresh local profile. No access to the user's existing tabs.
import {spawn} from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import {pathToFileURL,fileURLToPath} from "node:url";
import os from "node:os";
const A=path.resolve(path.dirname(fileURLToPath(import.meta.url)),".."), target=pathToFileURL(path.join(A,'index.html')).href;
const tmp=fs.mkdtempSync(path.join(os.tmpdir(),"a03-chrome-"));
const chrome=spawn('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', ['--headless=new','--disable-background-networking','--disable-component-update','--no-first-run','--no-default-browser-check','--user-data-dir='+tmp,'--remote-debugging-pipe','--window-size=1440,900','about:blank'],{stdio:['ignore','ignore','ignore','pipe','pipe']});
let seq=0, sessionId, buf='', cbs=new Map(), errors=[], tests=[];
const pause=n=>new Promise(r=>setTimeout(r,n));
function send(method,params={},id=sessionId){
 return new Promise((resolve,reject)=>{
  let k=++seq; cbs.set(k,m=>m.error?reject(Error(JSON.stringify(m.error))):resolve(m.result));
  chrome.stdio[3].write(JSON.stringify({method,params,id:k,sessionId:id})+'\0');
 });
}
chrome.stdio[4].setEncoding('utf8').on('data',chunk=>{
 let parts=(buf+chunk).split('\0');buf=parts.pop();
 for(let text of parts){
  let m=JSON.parse(text);
  if(cbs.has(m.id)){cbs.get(m.id)(m);cbs.delete(m.id)}
  if(m.method==='Runtime.exceptionThrown')errors.push(m.params.exceptionDetails.exception?.description||m.params.exceptionDetails.text);
  if(m.method==='Log.entryAdded'&&['error','warning'].includes(m.params.entry.level))errors.push(m.params.entry.text);
  if(m.method==='Runtime.consoleAPICalled'&&m.params.type==='error')errors.push(m.params.args[0]?.value);
 }
});
async function val(expression){
 let r=await send('Runtime.evaluate',{expression,awaitPromise:true,returnByValue:true,userGesture:true});
 if(r.exceptionDetails)throw Error(r.exceptionDetails.exception?.description||r.exceptionDetails.text);
 return r.result.value
}
async function until(expression){
 for(let i=0;i<120;i++){if(await val(expression))return;await pause(75)}
 throw Error('timeout '+expression)
}
async function point(s){return val("(()=>{let r=document.querySelector("+JSON.stringify(s)+").getBoundingClientRect();return {x:r.x+r.width/2,y:r.y+r.height/2}})()")}
async function mouse(type,p,more={}){await send('Input.dispatchMouseEvent',{type,...p,...more})}
async function drag(s,dx=80,dy=0){
 const p=await point(s);
 await mouse('mouseMoved',p);await mouse('mousePressed',p,{button:'left',buttons:1,clickCount:1});
 for(let i=1;i<=5;i++){await mouse('mouseMoved',{x:p.x+dx*i/5,y:p.y+dy*i/5},{button:'left',buttons:1});await pause(20)}
 await mouse('mouseReleased',{x:p.x+dx,y:p.y+dy},{button:'left',clickCount:1});await pause(160)
}
async function click(s){
 const p=await point(s);await mouse('mousePressed',p,{button:'left',buttons:1,clickCount:1});await mouse('mouseReleased',p,{button:'left',clickCount:1});await pause(160)
}
async function key(key,code){for(let type of ['keyDown','keyUp'])await send('Input.dispatchKeyEvent',{type,key,code:key,windowsVirtualKeyCode:code});await pause(140)}
async function screenshot(name){let r=await send('Page.captureScreenshot',{format:'png'});fs.writeFileSync(path.join(A,'qa',name+'.png'),Buffer.from(r.data,'base64'))}
async function check(name,expression){const pass=!!(await val(expression));tests.push({name,pass});console.log(name,pass);if(!pass)throw Error(name)}
const ready="document.querySelector('#panels img')?.naturalWidth>0 && document.querySelector('#error').hidden";
const stats={tests,errors};
const timer=setTimeout(()=>{console.error("Chrome test timeout");chrome.kill();process.exitCode=1},300000);
try{
 stats.version=(await send('Browser.getVersion')).product;
 const tar=(await send('Target.getTargets')).targetInfos.find(x=>x.type==='page');
 sessionId=(await send('Target.attachToTarget',{targetId:tar.targetId,flatten:true})).sessionId;
 for(let k of ['Page','Runtime','Log'])await send(k+'.enable');
 await send('Page.bringToFront');
 await send('Page.navigate',{url:target});await until(ready);await pause(220);
 await check('front',"location.hash==='#front' && document.querySelector('#panels img').naturalHeight===2560");
 await screenshot('desktop');
 await check('full image fits',"(()=>{let b=document.querySelector('#panels img').getBoundingClientRect(),s=document.querySelector('#stage').getBoundingClientRect(); return b.x>=s.x-1 && b.y>=s.y-1 && b.right<=s.right+1 && b.bottom<=s.bottom+1 && b.height>580})()");
 await click('#next');await check('next',"location.hash==='#r15'");
 await key('ArrowLeft',37);await check('left',"location.hash==='#front'");
 await key('ArrowRight',39);await check('right',"location.hash==='#r15'");await click('#prev');
 await click('[data-pass=clay]');await check('clay',"document.querySelector('#panels img').src.endsWith('/clay/front.png')");
 await click('#reset');await check('reset',"location.hash==='#front'");
 await drag('#stage',112,0);await check('orbit drag',"location.hash!=='#front'");
 await click('#home');await click('#play');await pause(1750);await check('auto orbit',"location.hash!=='#front'");await click('#play');
 let hash=await val('location.hash');await pause(1250);await check('pause','location.hash==='+JSON.stringify(hash));
 await click('#home');const size=await val("document.querySelector('#panels img').getBoundingClientRect().height");
 await mouse('mouseWheel',await point('#stage'),{deltaX:0,deltaY:-420});await pause(300);
 await check('wheel zoom',"document.querySelector('#panels img').getBoundingClientRect().height>"+size);
 await click('#actual');await check('actual pixels',"Math.abs(document.querySelector('#panels img').getBoundingClientRect().height-2560)<1");
 const y=(await point('#panels img')).y;await drag('#stage',15,72);await check('pan',"Math.abs(document.querySelector('#panels img').getBoundingClientRect().y+1280-("+y+"))>40");
 await click('#fit');await check('fit',"Math.abs(document.querySelector('#panels img').getBoundingClientRect().height-"+size+")<1");
 await click('#expand');await pause(1400);stats.fullscreen=await val("({enabled:document.fullscreenEnabled,element:document.fullscreenElement?.id,focus:document.hasFocus(),mode:document.querySelector('#app').classList.contains('focus')})");console.log(stats.fullscreen);await screenshot('fullscreen');await check('native fullscreen',"document.fullscreenElement?.id==='app'");await check('page fills window',"document.querySelector('#app').classList.contains('focus')");await click('#expand');await pause(1200);
 await check('exit fullscreen',"!document.fullscreenElement && !document.querySelector('#app').classList.contains('focus')");
 await click('#groups [data-group=half]');await check('half button',"location.hash==='#half_front'");
 await click('#groups [data-group=head]');await check('head group',"document.querySelector('#groupName').textContent.includes('头')");
 await click('#groups [data-group=detail]');await check('detail group',"document.querySelector('#list [data-id=handR]')!==null");
 await click('#groups [data-group=analysis]');await check('analysis group',"document.querySelector('#list [data-id=collar120]')!==null");
 await click('#groups [data-group=compare]');
 await val("location.hash='official'");await until("document.querySelectorAll('#panels img').length===2");await pause(150);await screenshot('official');
 await check('official side by side',"document.querySelector('[data-mode=slide]').disabled && document.querySelector('#panels img').naturalWidth===247");
 await val("location.hash='collar120/slide'");await until("!!document.querySelector('.divider')");await pause(180);
 await drag('.divider',90,0);await check('before and after slider',"Number(document.querySelector('.divider').getAttribute('aria-valuenow'))>54");await screenshot('slider');
 await click('[data-mode=pair]');await check('same view pair',"document.querySelectorAll('#panels img').length===2 && !document.querySelector('.divider')");
 await val("location.hash='half_front'");await pause(300);await screenshot('half');
 await send('Page.reload');await pause(350);await until(ready);await check('deep link refresh',"location.hash==='#half_front' && document.querySelector('#panels img').src.endsWith('/half_front.png')");
 await check('PNG link',"!!document.querySelector('#links a[href$=\"half_front.png\"]')");
 stats.assets=await val(`(async()=>{const paths=[...new Set(GALLERY.flatMap(x=>[x.src,x.clay,x.thumb,x.before,x.beforeClay]).filter(Boolean))];const failed=[];for (const p of paths){let im=new Image();im.src=p;try{await im.decode();if(!im.naturalWidth)failed.push(p)}catch{failed.push(p)}im=null}return {count:paths.length,failed}})()`);
 await check('browser decode',String(stats.assets.failed.length===0));
 {
  const idle="document.querySelector('#stage').getAttribute('aria-busy')==='false' && document.querySelector('#error').hidden";
  await click('#neckCheck');
  await until("location.hash==='#rearL/pair/spot' && "+idle);
  await check('105 degree A02 and A03',"document.querySelectorAll('#panels img').length===2 && document.querySelector('#panels img').src.endsWith('/assembly02/review/color/rearL.png') && document.querySelectorAll('#panels img')[1].src.endsWith('/assembly03/review/color/rearL.png')");
  await screenshot('neck');
  await click('[data-pass=clay]');await until("document.querySelector('#panels img').src.endsWith('/assembly02/review/clay/rearL.png')");
  await check('both clay pairs',"document.querySelectorAll('#panels img')[1].src.endsWith('/assembly03/review/clay/rearL.png')");
  await click('[data-pass=color]');await click('#swapRef');await until(idle);
  await check('A03 colour versus clay',"document.querySelector('#panels img').src.endsWith('/assembly03/review/clay/rearL.png') && document.querySelectorAll('#panels img')[1].src.endsWith('/assembly03/review/color/rearL.png')");
  await key('b',66);await until(idle);await check('restore A02 versus A03',"document.querySelector('#panels img').src.endsWith('/assembly02/review/color/rearL.png')");
  await click('#spotCheck');await until("location.hash==='#l120/pair/spot' && "+idle);
  await check('exact feedback location',"document.querySelectorAll('#panels img')[1].src.endsWith('/assembly03/review/color/l120.png') && parseFloat(document.querySelector('#percent').textContent)>125");
  await screenshot('spot');await key('0',48);await check('spot fit resets URL',"location.hash==='#l120/pair'");
  await key('c',67);await until("location.hash==='#l120/pair/spot' && "+idle);
  await click('#detailCheck');await until("location.hash==='#collar120/pair' && "+idle);
  await check('120 degree high resolution pair',"[...document.querySelectorAll('#panels img')].length===2 && [...document.querySelectorAll('#panels img')].every(n=>n.naturalWidth===1960 && n.naturalHeight===1400)");
  await screenshot('collar');await send('Page.reload');await pause(400);await until(ready);
  await check('collar pair refresh',"location.hash==='#collar120/pair' && document.querySelectorAll('#panels img')[1].src.endsWith('/art/collar120.png')");
  await click('#clearCheck');await until("location.hash==='#clearL' && document.querySelector('#panels img')?.src.endsWith('/art/clearL.png')");
  await check('Unobstructed profile',"document.querySelector('#shot').textContent.includes('无遮挡')");
  await screenshot('unobstructed');
  await key('x',88);await until("location.hash==='#collar120/pair' && "+idle);
  await check('one-key focus on 120',"document.querySelector('#panels img').src.endsWith('/baseline/collar120.png')");
  await key('n',78);await until("location.hash==='#rearL/pair/spot' && "+idle);
  await check('one-key focus on 105',"document.querySelector('#panels img').src.endsWith('/assembly02/review/color/rearL.png')");
  stats.routeTest=await val(`(async()=>{
    const delay=ms=>new Promise(r=>setTimeout(r,ms));
    const failures=[];let total=0;
    const stage=document.querySelector('#stage'),panels=document.querySelector('#panels');
    for(const shot of window.GALLERY){
      for(const key of ['src','clay']){
        if(!shot[key])continue;
        total++;
        const correct= new URL(shot[key],location.href).href;
        const route='#'+shot.id+(key==='clay'?'/clay':'');
        // Pace a complete URL sweep. Avoid Chrome's excessive same-page navigation limit.
        await delay(95);
        location.hash=route;
        let ok=false;
        for(let n=0;n<110;n++){
          await delay(24);
          const main=[...panels.querySelectorAll('img')].at(-1);
          if(stage.getAttribute('aria-busy')==='false'&&main?.src===correct&&main.naturalWidth===shot.w&&main.naturalHeight===shot.h&&document.querySelector('#error').hidden&&document.querySelector('#shot').textContent===shot.title){ok=true;break}
        }
        if(!ok)failures.push({route,observed:location.hash,title:document.querySelector('#shot').textContent,error:document.querySelector('#error').textContent});
        if(failures.length>=3)return {total,failures};
      }
    }
    return {total,failures};
  })()`);
  const expected=await val('GALLERY.length+GALLERY.filter(s=>s.clay).length');
  await check('all available local views and clay passes',String(stats.routeTest.total===expected && !stats.routeTest.failures.length));
  await check('entire gallery length',String(expected>=245 && stats.routeTest.total===expected));
  stats.pairs=await val(`(async()=>{
    const delay=ms=>new Promise(r=>setTimeout(r,ms));
    const failures=[];let total=0;
    const stage=document.querySelector('#stage'),panels=document.querySelector('#panels');
    for(const shot of GALLERY.filter(s=>s.before)){
      for(const key of ['src','clay']){
        if(!shot[key])continue;
        total++;
        const correct=[(key==='clay' && shot.beforeClay)||shot.before,shot[key]].map(path=>new URL(path,location.href).href);
        const route='#'+shot.id+'/pair'+(key==='clay'?'/clay':'');
        await delay(118);
        location.hash=route;
        let ok=false;
        for(let n=0;n<110;n++){
          await delay(24);
          const list=[...panels.querySelectorAll('img')];
          if(stage.getAttribute('aria-busy')==='false'&&list.length===2&&list.every((im,i)=>im.src===correct[i]&&im.complete&&im.naturalWidth>0)&&document.querySelector('#error').hidden){ok=true;break}
        }
        if(!ok)failures.push({route,observed:location.hash});
        if(failures.length>=3)return {total,failures};
      }
    }
    return {total,failures};
  })()`);
  const pairExpected=await val('GALLERY.filter(x=>x.before).reduce((acc,x)=>acc+1+Number(!!x.clay),0)');
  await check('both images of every available pair',String(stats.pairs.total===pairExpected && !stats.pairs.failures.length && pairExpected>=190));
  await val("location.hash='front'");await pause(350);
  for (const width of [1280,1024,390]){
    await send('Emulation.setDeviceMetricsOverride',{width,height:width===390?844:760,mobile:false,deviceScaleFactor:1});
    await pause(350);
    await screenshot('layout_'+width);
    await check('fit '+width,"(()=>{let b=document.querySelector('#panels img').getBoundingClientRect(),s=document.querySelector('#stage').getBoundingClientRect();return b.x>=s.x-1&&b.y>=s.y-1&&b.right<=s.right+1&&b.bottom<=s.bottom+1&&b.height>330&&document.documentElement.scrollWidth<=innerWidth+1})()");
  }
 }
 await key('x',88);await until("location.hash==='#collar120/pair' && document.querySelector('#stage').getAttribute('aria-busy')==='false'");
 await screenshot('phonePair');
 await check('small width matched framing',"[...document.querySelectorAll('#panels img')].every(el=>el.getBoundingClientRect().width>220)&&document.documentElement.scrollWidth<=innerWidth+1");
 await check('console',String(errors.length===0));
 stats.passed=true
}catch(e){stats.exception=String(e);console.error(e,errors);await screenshot('failure').catch(()=>{});process.exitCode=1}
finally{
 fs.writeFileSync(path.join(A,'qa/chrome.json'),JSON.stringify(stats,null,2));
 clearTimeout(timer);
 if(chrome.exitCode===null){send('Browser.close',{},null).catch(()=>{});await pause(700);if(chrome.exitCode===null)chrome.kill()}
 if(chrome.exitCode!==null)fs.rmSync(tmp,{recursive:true,force:true});
}
