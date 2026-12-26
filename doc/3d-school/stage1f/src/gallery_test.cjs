const fs=require('node:fs'),path=require('node:path'),os=require('node:os'),assert=require('node:assert/strict');
const {pathToFileURL}=require('node:url');
const {chromium}=require(require.resolve('playwright',{paths:[__dirname,path.join(os.homedir(),'.cache/codex-runtimes/codex-primary-runtime/dependencies/node')]}));
const root=path.resolve(__dirname,'..');
(async()=>{
 const browser=await chromium.launch({channel:'chrome',headless:true,chromiumSandbox:true});
 try{
  const page=await browser.newPage({viewport:{width:1440,height:960},offline:true}),errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  page.on('console',e=>{if(e.type()==='error')errors.push(e.text().slice(0,120))});
  page.on('request',q=>{if(!q.url().startsWith('file:'))errors.push(q.url())});
  await page.goto(pathToFileURL(path.join(root,'review.html')).href);
  const verify=async selector=>await page.locator(selector).evaluateAll(pics=>Promise.all(pics.map(async img=>{
   await img.decode();
   if(img.naturalWidth<500||img.parentNode.href!==img.src)throw new Error(img.src);
   return img.src;
  })));
  const capture=async name=>await page.screenshot({path:path.join(root,'work',name+'.png'),fullPage:true});
  await verify('#sheet');await capture('board');
  const sheets=new Set();
  for(const button of await page.locator('#choices button').all()){
    await button.click();const src=(await verify('#sheet'))[0];sheets.add(src);if(/(00_skull|hat_axis|orbit)\.png$/.test(src))await capture(path.basename(src,'.png'));
  }
  assert.equal(sheets.size,12);
  await page.keyboard.press('ArrowRight');await verify('#sheet');
  await page.locator('#pair').click();await verify('figure img');await capture('pair');
  const seen=new Set();
  for(const mode of ['clay','bare','head','close','hat']){
   await page.selectOption('select',mode);
   for(const button of await page.locator('#angles button').all()){
     await button.click();for(const src of await verify('figure img'))seen.add(src);
   }
  }
  assert.equal(seen.size,60);
  await page.setViewportSize({width:390,height:844});
  for(const view of ['#pair','#board']){
    await page.locator(view).click();assert.equal(await page.evaluate(()=>document.body.scrollWidth<=innerWidth),true);
  }
  assert.deepEqual(errors,[]);
  console.log('Verified offline gallery',sheets.size,'boards,',seen.size,'originals, desktop/mobile widths.');
 } finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
