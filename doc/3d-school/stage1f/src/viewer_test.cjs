// Run from stage1f with node src/viewer_test.cjs. Use --record for review evidence.
// This test opens the local HTML in a fresh offline profile with no model server.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const os = require('node:os');
const crypto = require('node:crypto');
const {pathToFileURL} = require('node:url');
const {chromium} = require(require.resolve('playwright', {
  paths: [__dirname, path.join(os.homedir(), '.cache/codex-runtimes/codex-primary-runtime/dependencies/node')]
}));
const root = path.resolve(__dirname, '..');
const layoutTest = process.argv.includes('--layout');
const record = process.argv.includes('--record');
assert(!(record && layoutTest));
const file = path.join(root, layoutTest ? 'work/viewer_initial.html' : 'School_1F.html');
const dir = path.join(root, record ? 'review' : 'work/viewer_test');
const sha = filename => crypto.createHash('sha256').update(fs.readFileSync(filename)).digest('hex');
const issues = [], external = [];
const report = {html_sha256:sha(file), mesh_sha256:[], poses:{}, interaction:[], resolutions:[],
                errors:issues, external_requests:external};
fs.mkdirSync(dir, {recursive:true});

async function test(page) {
  page.on('console', msg => { if (msg.type() === 'error') issues.push(msg.text().slice(0,160)); });
  page.on('pageerror', err => issues.push(err.message.slice(0,160)));
  page.on('request', req => { if (!req.url().startsWith('file:')) external.push(new URL(req.url()).protocol); });
  const frame = () => page.evaluate(() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(() => r()))));
  async function press(selector, value) {
    const target = value === undefined ? page.locator(selector) : page.locator(selector+' [data-value="'+value+'"]');
    await target.click();
    await frame();
    if (value !== undefined) assert.equal(await target.getAttribute('aria-pressed'), 'true', selector+' '+value);
  }
  const snap = name => page.screenshot({path:path.join(dir, 'viewer_'+name+'.png'), fullPage:true});
  const read = () => page.evaluate(() => ({...state}));
  const assertState = async fields => {
    const current = await read();
    for (const key of Object.keys(fields)) assert.equal(current[key], fields[key], key+' '+JSON.stringify(current));
  };
  // Query each actual WebGL context after presentation. The matrices must match.
  const inspect = async () => {
    const data = await page.evaluate(() => [...document.querySelectorAll('canvas')].map(canvas => {
      const gl = canvas.getContext('webgl2'), program = gl.getParameter(gl.CURRENT_PROGRAM);
      const get = key => gl.getUniform(program,gl.getUniformLocation(program,key));
      const axes = ['rightAxis','upAxis','towardEye','origin','frame'].flatMap(name => [...get(name)]);
      axes.push(get('cameraDistance'),get('mode'));
      const W = gl.drawingBufferWidth, H = gl.drawingBufferHeight;
      const px = new Uint8Array(W*H*4);
      gl.readPixels(0,0,W,H,gl.RGBA,gl.UNSIGNED_BYTE,px);
      let occupied=0,colour=0,dark=0,hash=2166136261,top=0;
      for (let i=0;i<px.length;i+=4) {
        if (px[i+3] < 246) continue;
        occupied++;
        const a=px[i],b=px[i+1],c=px[i+2];
        if (Math.max(a,b,c) - Math.min(a,b,c) > 14) colour++;
        if (a+b+c===0) dark++;
        hash = Math.imul(hash ^ i,16777619);
        hash = Math.imul(hash ^ (a | (b<<8) | (c<<16)),16777619);
        if (i >= px.length-4*W) top++;
      }
      return {W,H,axes,occupied,colour,dark,hash:hash>>>0,top,gl_error:gl.getError()};
    }));
    assert.deepEqual(data[0].axes, data[1].axes, 'unsynchronised camera or shading');
    for (const p of data) {
      assert.equal(p.gl_error, 0);
      assert.ok(p.occupied > p.W*p.H*0.025, 'empty canvas');
    }
    return data;
  };
  await page.goto(pathToFileURL(file).href);
  await page.waitForFunction(() => document.querySelector('#notice').hidden,undefined,{timeout:25000});
  await frame();
  const meta = await page.evaluate(() => ({titles:[...document.querySelectorAll('.badge')].map(b=>b.textContent),
    digest:sourceSHA256, scene:scenes, stride, bytes:expectedLength, loaded:panels.length}));
  assert.deepEqual(meta.titles, ['1E',layoutTest?'1E':'1F']);
  assert.equal(meta.loaded, 2);
  report.mesh_sha256 = meta.digest;
  report.triangles = meta.scene.map(s => Object.values(s).reduce((n,[,count]) => n+count/3,0));
  report.stride = meta.stride; report.buffer_bytes = meta.bytes;
  if (!layoutTest) {
    assert.notEqual(meta.digest[0],meta.digest[1]);
    for (const group of ['shell','hair','hat']) assert.notDeepEqual(meta.scene[0][group],meta.scene[1][group]);
  }
  for (const [index,name] of ['base',layoutTest?'base':'final'].entries()) {
    const source = path.join(root,'work/root/'+name+'.tri');
    if (fs.existsSync(source)) assert.equal(sha(source),meta.digest[index],name+' stale source');
  }
  await assertState({layout:'pair',reverse:false,mode:'toon',hair:true,hat:false,yaw:90,pitch:0,lens:'ortho'});
  await snap('desktop');
  const angles = ['0,0','45,0','70,0','90,0','135,0','180,0'];
  const pitch = ['0,15','0,20','0,25','0,30','0,35','45,20','0,-15','45,-15'];
  const bare = ['0,0','45,0','90,0','135,0'];
  const cases = {
    clay:[bare, 'clay',false,false,false],
    bare:[bare, 'flat',false,false,true],
    head:[angles.concat(pitch),'toon',true,false,true],
    hat:[bare.concat('0,15','0,20','0,25','45,20'),'toon',true,true,true]
  };
  for (const [preset,[poses,mode,hair,hat,features]] of Object.entries(cases)) {
    await press('#display',preset);
    await assertState({mode,hair,hat,brows:features,face:features,glints:features,eyes:true,focus:hat?'bust':'head'});
    report.poses[preset] = {};
    for (const p of poses) {
      const [yaw,tilt] = p.split(',').map(Number);
      await press(tilt?'#oblique':'#level',p);
      await assertState({yaw,pitch:tilt,zoom:1,dx:0,dy:0});
      const canvases = await inspect();
      if (layoutTest) assert.equal(canvases[0].hash,canvases[1].hash);
      else assert.notEqual(canvases[0].hash,canvases[1].hash,preset+' '+p+' unchanged');
      for (const image of canvases) {
        if (preset === 'clay') assert.equal(image.colour,0,'colour in clay');
        else assert.ok(image.colour > 150,'missing material colour');
        assert.equal(image.top,0,'clipped crown '+preset+' '+p);
      }
      report.poses[preset][p] = canvases.map(({occupied,colour,hash})=>({occupied,colour,hash}));
      if ((preset==='clay' && p==='90,0') || (preset==='hat' && p==='0,20')) await snap(preset);
    }
    for (const i of [0,1]) assert.equal(new Set(Object.values(report.poses[preset]).map(v=>v[i].hash)).size,poses.length);
  }
  await press('#display','clay'); await press('#level','45,0');
  const eyeOn = await inspect();
  await press('summary'); await press('#socket');
  await assertState({eyes:false,brows:false});
  assert.ok(await page.locator('#glints').isDisabled());
  const eyeOff = await inspect();
  for (const i of [0,1]) assert.notEqual(eyeOn[i].hash,eyeOff[i].hash);
  await press('#socket');
  await assertState({eyes:true,brows:false});
  await press('#mode','black');
  const black = await inspect();
  for (const image of black) {
    assert.equal(image.colour,0);
    assert.ok(image.dark>500 && image.dark<image.W*image.H*0.9);
  }
  await press('#closeOptions');
  await press('#display','head'); await press('#focus','chest');
  await press('#lens','85');
  assert.ok((await inspect())[0].axes.at(-2)>0);
  await press('#focus','full');
  assert.ok((await inspect())[0].occupied>0);
  await press('#focus','eyes');
  await press('#reset');
  report.interaction.push('eye-core visibility and recovery','silhouette','85 mm','chest, full and detail crops');
  await press('#swap');
  const panels = await page.locator('#boards canvas').evaluateAll(list=>list.map(n=>n.getBoundingClientRect().left));
  assert.ok(panels[0]>panels[1]);
  await press('#layout','B');
  assert.ok(!await page.locator('#base').isVisible());
  await press('#swap');
  assert.ok(!await page.locator('#revision').isVisible());
  await press('#reset');
  report.interaction.push('swap','single-panel switch','reset');
  const old = await inspect();
  const base = await page.locator('#base').boundingBox();
  const revision = await page.locator('#revision').boundingBox();
  await page.mouse.move(base.x+100,base.y+130);
  await page.mouse.down();
  await page.mouse.move(base.x+175,base.y+155,{steps:3});
  await page.mouse.up();
  await frame();
  await assertState({yaw:60,pitch:8});
  const dragged = await inspect();
  for (const i of [0,1]) assert.notEqual(old[i].hash,dragged[i].hash);
  await page.mouse.move(revision.x+revision.width/2,revision.y+revision.height/2);
  await page.mouse.wheel(0,-150);
  await page.waitForFunction(()=>state.zoom>1);
  await frame(); await inspect();
  await page.keyboard.down('Shift');
  await page.mouse.down();
  await page.mouse.move(revision.x+revision.width/2+53,revision.y+revision.height/2+18);
  await page.mouse.up();
  await page.keyboard.up('Shift');
  await frame(); await inspect();
  assert.ok((await read()).dx>0.1);
  await page.mouse.dblclick(revision.x+160,revision.y+160);
  await frame();
  await assertState({yaw:60,pitch:8,zoom:1,dx:0,dy:0});
  await page.locator('#base').press('ArrowLeft');
  await assertState({yaw:59});
  await page.locator('#yaw').fill('-45.5'); await page.locator('#yaw').press('Enter');
  await page.locator('#pitch').fill('35'); await page.locator('#pitch').press('Enter');
  await assertState({yaw:-45.5,pitch:35});
  await inspect();
  await press('#line');
  await page.mouse.move(base.x+100,base.y+120);
  const guide = await page.locator('.guide').boundingBox();
  assert.ok(Math.abs(guide.y-(base.y+120))<2);
  await press('#reset');
  report.interaction.push('left drag rotates both','right wheel zooms both','shift-drag pans both','double-click centres','keyboard','manual angles','horizontal guide');
  for (const [width,height] of [[1280,720],[1024,768],[390,844],[320,740]]) {
    await page.setViewportSize({width,height}); await frame();
    const dims = await page.evaluate(()=>({overflow:document.documentElement.scrollWidth-window.innerWidth,
        visible:[...document.querySelectorAll('canvas')].map(el=>el.clientWidth),ok:document.querySelector('#notice').hidden}));
    assert.equal(dims.overflow,0); assert.ok(dims.ok && dims.visible.every(w=>w>120));
    if (width===390) {
      await press('#display','head'); await press('#level','45,0'); await inspect(); await snap('mobile');
      await press('summary');
      const box = await page.locator('#options').boundingBox();
      assert.ok(box.x>=0 && box.x+box.width<=width);
      await press('#closeOptions');
    }
    report.resolutions.push([width,height]);
  }
  assert.deepEqual(issues,[]);
  assert.deepEqual(external,[]);
}

(async()=>{
  const browser = await chromium.launch({channel:'chrome',headless:true,chromiumSandbox:true,args:['--use-angle=swiftshader']});
  try {
    report.browser = 'Chrome '+browser.version()+' · headless SwiftShader';
    const page = await browser.newPage({viewport:{width:1440,height:900},offline:true});
    report.resolutions.push([1440,900]);
    await test(page);
    fs.writeFileSync(path.join(dir,'viewer.json'),JSON.stringify(report,null,2)+'\n');
    const poses = Object.values(report.poses).flatMap(section => Object.keys(section));
    console.log('PASS', report.browser, report.triangles, poses.length+' pairs, 4 presets, '+new Set(poses).size+' poses, '+report.interaction.length+' actions, 5 viewports, offline');
  } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });

