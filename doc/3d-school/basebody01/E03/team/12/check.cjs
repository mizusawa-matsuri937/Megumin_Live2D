/* Read-only audit of the local, static gallery. No browser or executed gallery data. */
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const {normalise, registered, ring, defaults, reference, encode, decode, candidates, groups} = require('./art/gallery.js');
const base = path.resolve(__dirname,'../..');
const auditTeams = process.argv.includes('--teams');
const errors = [], warnings = [], files = new Set(), dimensions = new Map(), byGroup = {}, byMode = {}, byStep = {};
const allowed = [base,path.join(base,'../E02-neck/review'),path.join(base,'../E02-neck/art/thumb'),
  path.join(base,'../E02-integrated/review'),path.join(base,'../E01/review'),path.join(base,'../../assembly03/review')].map(p=>path.resolve(p));
function existing(route, requireImage=false) {
  if (!route) return;
  if (/^(?:\w+:|\/)/.test(route)) {errors.push('非相对路径 '+route);return;}
  const rel = decodeURIComponent(route.split(/[?#]/)[0]);
  const file = path.resolve(base,rel);
  const ok = f => allowed.some(a=>f===a || f.startsWith(a+path.sep));
  if (!ok(file) || /\.(?:blend1|env)$/i.test(file)) { errors.push('未进入 '+route); return; }
  if (!fs.existsSync(file)) { errors.push('文件缺失 '+route); return; }
  if (!ok(fs.realpathSync(file))) { errors.push('符号链接指向其他位置 '+route); return; }
  if (!requireImage || dimensions.has(file)) return dimensions.get(file);
  const fd=fs.openSync(file,'r');
  const block=Buffer.alloc(8192);
  const n=fs.readSync(fd,block,0,block.length,0);
  fs.closeSync(fd);
  const d=block.subarray(0,n);
  const size=fs.statSync(file).size;
  if (!size) errors.push('空文件 '+route);
  let w,h;
  if (d.length>=24 && d.toString('latin1',0,8)==='\x89PNG\r\n\x1a\n') {
    w=d.readUInt32BE(16); h=d.readUInt32BE(20);
  } else if (d.toString('latin1',0,2)==='\xff\xd8') {
    let p=2;
    while (p+9<d.length && d[p]===255) {
      const code=d[p+1];
      if ([192,193,194,195].includes(code)) {
        w=d.readUInt16BE(p+7); h=d.readUInt16BE(p+5); break;
      }
      const seg=d.readUInt16BE(p+2);
      if (seg<2) break;
      p+=seg+2;
    }
  } else if (d.toString('ascii',8,12)==='WEBP') {
    const code=d.toString('ascii',12,16);
    if (code==='VP8X') {w=1+d.readUIntLE(24,3);h=1+d.readUIntLE(27,3);}
    else if (code==='VP8 ') {w=d.readUInt16LE(26)&16383;h=d.readUInt16LE(28)&16383;}
    else if (code==='VP8L') {const bits=d.readUInt32LE(21);w=(bits&16383)+1;h=((bits>>14)&16383)+1;}
  } else if (/\.svg$/i.test(file)) {
    const tag=d.toString().match(/<svg\b[^>]*>/)?.[0] || '';
    w=Number(tag.match(/\bwidth=["']([\d.]+)(?:px)?["']/)?.[1]);
    h=Number(tag.match(/\bheight=["']([\d.]+)(?:px)?["']/)?.[1]);
  }
  if (!(w>0 && h>0)) errors.push('图像头或尺寸无法确认 '+route);
  const result={w,h,size};
  dimensions.set(file,result); return result;
}
function inputs(){
  if (auditTeams) {
    const items=[];
    for (let id=1;id<12;id++) {
      const data=path.join(base,'team',String(id).padStart(2,'0'),'gallery.json');
      if (fs.existsSync(data)) items.push(...JSON.parse(fs.readFileSync(data,'utf8')));
    }
    return {items};
  }
  const source=fs.readFileSync(path.join(base,'art/data.js'),'utf8');
  return JSON.parse(source.trim().replace(/^window\.E03\s*=\s*/,'').replace(/;\s*$/,''));
}
const data = inputs();
const gallery=normalise(data);
const checks = {mode:auditTeams?'team manifests':'installed gallery',home:gallery.home.id,
  items:gallery.items.length, frames:0, files:0, grouped:byGroup, passes:byMode, stages:byStep,
  registeredFrames:0, linksRoundTripped:0, angleSets:0, native1440x2560:0, belowFullHeight:[], missingGroups:[], missingPoses:[]};
if (!auditTeams) {
  for (const name of [data.blend || data.model || 'model/Megumin_BaseBody_E03.blend',data.report||'report.html',data.qa||'qa/','art/data.js','art/gallery.js','art/review.js','art/review.css','art/viewer-emblem.svg','index.html']) existing(name);
  if (data.home && !gallery.byId.has(data.home)) errors.push('初始条目不存在 '+data.home);
  for (let i=0;i<20;i++) {
    const id='P'+String(i).padStart(2,'0');
    if (!gallery.byId.has(id)) checks.missingPoses.push(id);
  }
}
const collectLinks = a => { for (const obj of a.links || []) existing(obj.href); };
collectLinks(data);
for (const original of data.items) {
  if (!original?.id || !original.title || !original.group || !original.frames?.length || original.frames.some(f=>!f.src))
    errors.push('缺少必填字段 '+original?.id);
}
for (const item of gallery.items) {
  if (!(item.group in groups)) warnings.push('未知分类 '+item.group);
  byGroup[item.group]=(byGroup[item.group]||0)+1;
  if (item.thumb) existing(item.thumb,true);
  if (item.defaultIndex!=null && !item.frames[item.defaultIndex]) errors.push('无效初始帧 '+item.id);
  if (item.defaultView && item.defaultView!=='single' && !reference(gallery,defaults(item)))
    warnings.push('默认对照没有同机位 '+item.id);
  const rings=new Set();
  const unique=new Set();
  collectLinks(item);
  for (const f of item.frames) {
    collectLinks(f);checks.frames++;
    byMode[f.mode]=(byMode[f.mode]||0)+1;
    byStep[f.step]=(byStep[f.step]||0)+1;
    const spec=JSON.stringify([f.pair,f.variant,f.mode,f.step]);
    if (unique.has(spec)) errors.push('无法区分的帧 '+f.id+' '+spec);
    unique.add(spec);
    if (f.thumb) existing(f.thumb,true);
    const img=existing(f.src,true);
    files.add(f.src);
    if (img?.w===1440 && img?.h===2560) checks.native1440x2560++;
    if (item.group==='poses' && f.mode==='material' && f.step==='target' && img && (img.h<2560 || img.w<1440))
      checks.belowFullHeight.push(f.src);
    const angles=ring(item,f);
    if (!angles.includes(f)) errors.push('无法找到本帧 '+f.src);
    if (angles.length>1) rings.add(JSON.stringify([f.variant,f.mode,f.step]));
    const refs=candidates(gallery,f);
    if (refs.length) checks.registeredFrames++;
    for (const ref of refs) {
      const twin=existing(ref.src,true);
      if (img && twin && !registered(img.w,img.h,twin.w,twin.h)) errors.push('画幅不一致 '+f.pair+' '+f.src+' '+ref.src);
      if (f.angle!==ref.angle) warnings.push('同一机位的角度值不同 '+f.pair);
    }
    for (const view of (refs.length?['single','pair','slide']:['single'])) {
      const ref=refs.at(-1);
      const result=decode(gallery,encode(f,view,ref,!!f.ruler,.317));
      if (result.f!==f || result.layout!==view || view!=='single' && result.ref!==ref ||
          view==='slide' && result.cut!==.317 || !!f.ruler!==result.ruler) errors.push('锚点往返异常 '+f.src);
      checks.linksRoundTripped++;
    }
    if (f.ruler && !(f.ruler.zTop>f.ruler.zBottom)) errors.push('标尺缺少正交画幅 '+f.src);
  }
  checks.angleSets+=rings.size;
}
checks.files=files.size;
checks.missingGroups=Object.keys(groups).filter(k=>!(k in byGroup));
checks.warnings=[...new Set(warnings)];
checks.errors=[...new Set(errors)];
checks.scope='仅检查本地路径、图像头、宽高、视图配对、URL 和覆盖范围。画面、机位矩阵与交互需另行核对。';
console.log(JSON.stringify(checks,null,2));
if (errors.length) process.exitCode=1;
