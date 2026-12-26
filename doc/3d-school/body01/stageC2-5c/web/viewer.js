// WebGL2 viewer. Coordinates in the bundle are Blender world coordinates
// (+X forward, +Y character's left). Original Tripo GLB data stays Y-up.
import * as T from 'three';
import {OrbitControls} from 'three/addons/controls/OrbitControls.js';
import {GLTFLoader} from 'three/addons/loaders/GLTFLoader.js';
import {MeshoptDecoder} from 'three/addons/libs/meshopt_decoder.module.js';
import {taper} from './field.mjs';

export const C=__SETTINGS__;
const fromBlender=new T.Matrix4().makeRotationX(-Math.PI/2);
const toBlender=fromBlender.clone().invert();
const matrix=rows=>new T.Matrix4().set(...rows.flat());
const vec=([x,y,z])=>new T.Vector3(x,z,-y);
const colors=new Map();
export const all=[];
const cameras={
 waist:'裙摆正面',trim:'左前斜视',overall:'全身',coat:'右前斜视',m45:'右 45°',p45:'左 45°',m90:'右侧',p90:'左侧',back:'背面',rear45:'左后斜',
 belt:'腰带',buckle:'银扣',side:'腰扣侧面',upper:'上身',skin:'袜口',legs:'双腿',knees:'膝盖',boots:'长靴',laces:'系绳',sole:'鞋底'
};
function materialB(key){
 const k='new-'+key;
 if(!colors.has(k)){
  verify(C.paletteB[key],'材质 '+key);
  const m=new T.MeshPhysicalMaterial(C.paletteB[key]);
  m.name=key;
  colors.set(k,m)
 }
 return colors.get(k)
}
function verify(ok,what){if(!ok)throw Error('数据校验未通过 · '+what)}
async function sha(a){
 return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',a)),b=>b.toString(16).padStart(2,'0')).join('')
}
export async function loadLayer(key,source){
 const info=C.layers[key];
 verify(info&&source.length%4===0,key);
 let b;
 // Native decoder is faster on recent Chrome. Fallback is chunked to avoid
 // copying a large Latin-1 string for either complete 4K GLB.
 if(Uint8Array.fromBase64)b=Uint8Array.fromBase64(source).buffer;
 else {
  const n=source.length/4*3-(source.endsWith('==')?2:source.endsWith('=')?1:0);
  const result=new Uint8Array(n);
  for(let i=0,o=0;i<source.length;i+=262144){
   const str=atob(source.slice(i,i+262144));
   for(let j=0;j<str.length;j++)result[o++]=str.charCodeAt(j)
  }
  b=result.buffer
 }
 if(info.gz)b=await new Response(new Blob([b]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer();
 verify(b.byteLength===info.size&&(!crypto.subtle||await sha(b)===info.sha),key);
 return b
}
function add(id,geometry,mat,transform,renewed=mat){
 if(!geometry.boundingSphere)geometry.computeBoundingSphere();
 const mesh=new T.Mesh(geometry,mat);
 mesh.name=C.meshes[id]?.label||id;
 mesh.matrixAutoUpdate=false;
 mesh.matrix.copy(transform);
 mesh.matrixWorldNeedsUpdate=true;
 mesh.castShadow=!/^(hand|glove)/.test(id);
 mesh.receiveShadow=true;
 all.push({id,mesh,mat,renewed})
}
async function original(data){
 const file=await new GLTFLoader().setMeshoptDecoder(MeshoptDecoder).parseAsync(data,'');
 const objects=[];
 file.scene.traverse(o=>{if(o.isMesh)objects.push(o)});
 file.scene.updateMatrixWorld(true);
 verify(objects.length===1&&objects[0].material.map?.image?.width===4096,'GLB');
 return objects[0]
}
async function replaceHost(source,oldBits,kept,zones,read){
 const tri=C.triangles,idx=source.geometry.index.array;
 verify(idx.length===3*tri.C01 && zones.length===C.host.base,'宿主面');
 const original=new Uint32Array(C.host.base*3),current=new Uint32Array(C.host.kept*3);
 const keys=C.host.groups;
 const starts=new Uint32Array(keys.length);
 let offset=0;
 for(let i=0;i<keys.length;i++){
  starts[i]=offset;offset+=3*keys[i][1]
 }
 verify(offset===current.length,'分区合计');
 let s=0,p=0,removed=0;
 for(let i=0,j=0;i<tri.C01;i++,j+=3){
  const bit=1<<(i&7);
  if(!(kept[i>>3]&bit))continue;
  verify(oldBits[i>>3]&bit,'C25 原面');
  const zone=zones[s/3];
  original[s++]=idx[j];original[s++]=idx[j+1];original[s++]=idx[j+2];
  if(zone===255){removed++;continue}
  const a=starts[zone];
  current[a]=idx[j];current[a+1]=idx[j+1];current[a+2]=idx[j+2];
  starts[zone]=a+3;p+=3;
 }
 verify(s===original.length&&p===current.length&&removed===C.host.removed,'腰部裁切');
 if(crypto.subtle){
  const [a,b]=await Promise.all([sha(original),sha(current)]);
  verify(a===C.host.base_index_sha256&&b===C.host.index_sha256,'宿主面顺序与材质索引')
 }
 const buffer=index=>{
  const g=new T.BufferGeometry();
  for(const [k,v] of Object.entries(source.geometry.attributes))g.setAttribute(k,v);
  g.setIndex(new T.BufferAttribute(index,1));
  g.boundingSphere=source.geometry.boundingSphere.clone();
  return g
 };
 const host=buffer(current),mats=[];
 offset=0;
 for(const [k,n] of keys){
  if(!n)continue;
  host.addGroup(offset,3*n,mats.length);offset+=3*n;
  mats.push(materialB(k))
 }
 await applyChange('hostTint',host,mats,source.matrixWorld,read);
 add('bodyB',host,mats,source.matrixWorld)
}
function pleatMaterial(isNew){
 const cache=isNew?'pleatMixC':'pleatMixB';
 if(colors.has(cache))return colors.get(cache);
 const outer=materialB('skirt'),inner=materialB('skirt_inner');
 const m=outer.clone();
 m.name=(isNew?'C25C':'C25B')+' · 裙片色阶';
 m.customProgramCacheKey=()=>cache;
 m.onBeforeCompile=shader=>{
  const a=shader.uniforms;
  a.innerDye={value:inner.color};
  a.innerLight={value:inner.emissive.clone().multiplyScalar(inner.emissiveIntensity)};
  a.innerFinish={value:new T.Vector3(inner.roughness,inner.metalness,inner.specularIntensity)};
  const vary='varying float dyeControl;\n';
  shader.vertexShader=vary+'attribute vec2 dyeInputs;\n'+shader.vertexShader.replace(
   '#include <begin_vertex>','#include <begin_vertex>\ndyeControl=dyeInputs.'+(isNew?'y':'x')+';');
  const surface=T.ShaderChunk.lights_physical_fragment.replace(
   'float specularIntensityFactor = specularIntensity;',
   'float specularIntensityFactor = mix(specularIntensity,innerFinish.z,pleatMix);');
  shader.fragmentShader=vary+'uniform vec3 innerDye;\nuniform vec3 innerLight;\nuniform vec3 innerFinish;\n'+shader.fragmentShader
   .replace('#include <color_fragment>','#include <color_fragment>\nfloat pleatMix=smoothstep(0.31,0.69,dyeControl); diffuseColor.rgb=mix(diffuseColor.rgb,innerDye,pleatMix); totalEmissiveRadiance=mix(totalEmissiveRadiance,innerLight,pleatMix);')
   .replace('#include <metalnessmap_fragment>','#include <metalnessmap_fragment>\nroughnessFactor=mix(roughnessFactor,innerFinish.x,pleatMix); metalnessFactor=mix(metalnessFactor,innerFinish.y,pleatMix);')
   .replace('#include <lights_physical_fragment>',surface)
 };
 colors.set(cache,m);
 return m
}

// Move affected draw indices out of the original group once. Both versions
// use exactly the same position, normal and triangle streams. A dedicated
// corner attribute permits discontinuous weights across shared vertex ids.
async function applyChange(key,g,mats,matrix,read){
 const count=C.change.counts[key];
 if(!count)return;
 const bytes=await read(key),offsets=new Uint32Array(bytes),values=new Float32Array(bytes);
 verify(bytes.byteLength===40*count,key+' 记录数');
 const group=g.groups.find(b=>mats[b.materialIndex].name==='skirt_inner');
 verify(group&&count<=group.count/3,key+' 材质分区');
 const ix=g.index.array;
 const pos=g.attributes.position,norm=g.attributes.normal;
 const saved=new Uint32Array(ix.length-3*count);
 const p=new Float32Array(9*count),n=new Float32Array(p.length),w=new Float32Array(3*count);
 const one=new Uint32Array(w.length),controls=new Float32Array(2*w.length);
 const start=group.start,end=start+group.count;
 let src=0,dst=0,last=-1;
 for(let i=0;i<count;i++){
  const k=offsets[i*10],a=start+3*k;
  verify(k>last && a+3<=end,key+' 面序');
  saved.set(ix.subarray(src,a),dst);dst+=a-src;
  for(let j=0;j<3;j++){
   const v=ix[a+j],corner=i*3+j,c=corner*3;
   p[c]=pos.getX(v);p[c+1]=pos.getY(v);p[c+2]=pos.getZ(v);
   n[c]=norm.getX(v);n[c+1]=norm.getY(v);n[c+2]=norm.getZ(v);
   w[corner]=values[10*i+j+1];
   controls[2*corner]=values[10*i+j+4];controls[2*corner+1]=values[10*i+j+7];
   verify(w[corner]>=0&&w[corner]<=1,key+' 角点');
   one[corner]=corner
  }
  last=k;src=a+3
 }
 saved.set(ix.subarray(src),dst);
 verify(dst+ix.length-src===saved.length,key+' 旧面移除');
 for(const other of g.groups)if(other.start>group.start)other.start-=3*count;
 group.count-=3*count;
 g.setIndex(new T.BufferAttribute(saved,1));
 const tint=new T.BufferGeometry();
 tint.setAttribute('position',new T.BufferAttribute(p,3));
 tint.setAttribute('normal',new T.BufferAttribute(n,3));
 tint.setAttribute('pleatWeight',new T.BufferAttribute(w,1));
 tint.setAttribute('dyeInputs',new T.BufferAttribute(controls,2));
 tint.setIndex(new T.BufferAttribute(one,1));
 add(key,tint,pleatMaterial(false),matrix,pleatMaterial(true))
}

function existingMaterial(k){
 const key='old-'+k;
 if(!colors.has(key))colors.set(key,new T.MeshPhysicalMaterial(C.palette[k]));
 return colors.get(key)
}

async function extra(key,read){
 const meta=C.meshes[key];
 const [vbuf,fbuf]=await Promise.all([read(key+'V'),read(key+'F')]);
 const v=new Float32Array(vbuf),f=new Uint32Array(fbuf);
 verify(v.length===3*meta.vertices&&f.length===3*meta.faces,key);
 for(let i=1;i<f.length;i++)f[i]+=f[i-1];
 verify(!crypto.subtle||await sha(f)===meta.index_sha256,key+' 索引');
 const g=new T.BufferGeometry();
 g.setAttribute('position',new T.BufferAttribute(v,3));
 g.setIndex(new T.BufferAttribute(f,1));
 g.computeVertexNormals();
 let start=0;
 meta.groups.forEach(([,count],i)=>{g.addGroup(start,3*count,i);start+=3*count});
 return g
}
async function joinCarrier(g,source,read,waist=false){
 const seam=new Uint32Array(await read(waist?'jointB':'joint'));
 const pos=source.geometry.attributes.position,normal=source.geometry.attributes.normal;
 const q=new T.Vector3(),r=new T.Vector3();
 const n=g.attributes.normal;
 let maxErr=0;
 for(let i=0;i<seam.length;i+=2){
  const dst=seam[i],old=seam[i+1];
  q.fromBufferAttribute(pos,old).applyMatrix4(source.matrixWorld);
  r.fromBufferAttribute(g.attributes.position,dst).applyMatrix4(fromBlender);
  maxErr=Math.max(maxErr,q.distanceTo(r));
  q.fromBufferAttribute(normal,old).transformDirection(source.matrixWorld).transformDirection(toBlender);
  n.setXYZ(dst,q.x,q.y,q.z)
 }
 verify(seam.length===C.seams[waist?'waist':'original']*2&&maxErr<2e-7,waist?'腰部补面接缝':'上衣接缝');
}
async function appendHands(read){
 const [raw,glove,weight,coeff]=await Promise.all([read('origHand').then(original),extra('cloth',read),read('colors'),read('taper')]);
 const g=raw.geometry,atr=g.attributes;
 const ns=new Float32Array(atr.normal.count*3);
 for(let i=0;i<atr.normal.count;i++){
  ns[3*i]=atr.normal.getX(i);ns[3*i+1]=atr.normal.getY(i);ns[3*i+2]=atr.normal.getZ(i)
 }
 const [pos,normal]=taper(atr.position.array,ns,new Float64Array(coeff));
 verify(!crypto.subtle||(await sha(pos)===C.positions&&await sha(normal)===C.normals),'H02-S 坐标与法线');
 g.setAttribute('position',new T.BufferAttribute(pos,3));g.setAttribute('normal',new T.BufferAttribute(normal,3));g.computeBoundingSphere();
 const m=raw.material;
 m.normalScale.set(.22,.22);m.metalness=0;m.roughness=.746;m.roughnessMap=null;m.metalnessMap=null;
 const vecs=v=>'vec3('+v.map(n=>n.toFixed(8)).join(',')+')'
 const bias=C.skin.add_at_0.map((x,i)=>x+(C.skin.add_at_1[i]-x)*C.weight);
 m.onBeforeCompile=shader=>{
  shader.fragmentShader=shader.fragmentShader.replace('#include <map_fragment>','#include <map_fragment>\nvec3 handRGB=min(vec3(1.0),diffuseColor.rgb*'+vecs(C.skin.gain)+'+'+vecs(bias)+'); diffuseColor.rgb=handRGB*'+C.scale.toFixed(5)+'; totalEmissiveRadiance=handRGB*0.30;')
 };
 const w=new Uint8Array(weight);
 const col=new Float32Array(w.length*3),a=new T.Color(0x3a324b),z=new T.Color(0x686080);
 for(let i=0;i<w.length;i++){
  const v=w[i]/255;
  col[i*3]=a.r+(z.r-a.r)*v;col[i*3+1]=a.g+(z.g-a.g)*v;col[i*3+2]=a.b+(z.b-a.b)*v;
 }
 glove.setAttribute('color',new T.BufferAttribute(col,3));
 const fabric=new T.MeshStandardMaterial({vertexColors:true,roughness:.76});
 for(const sd of ['R','L']){
  add('hand'+sd,g,m,fromBlender.clone().multiply(matrix(C.matrix[sd].hand)).multiply(toBlender));
  add('glove'+sd,glove,fabric,fromBlender.clone().multiply(matrix(C.matrix[sd].glove)))
 }
}
export async function prepare(read,progress){
 await MeshoptDecoder.ready;
 progress(1,'解码校服与双手');
 let done=1;
 const step=t=>progress(++done,t);
 const raw=read('origBody').then(original);
 const hands=appendHands(read).then(()=>step('已核对双手与手套'));
 const host=Promise.all([raw,read('kept'),read('kept25'),read('zonesB')]).then(async ([data,old,kept,zones])=>{
  if(!data.geometry.boundingSphere)data.geometry.computeBoundingSphere();
  await replaceHost(data,new Uint8Array(old),new Uint8Array(kept),new Uint8Array(zones),read);
  step('已核对原裙片和角点权重')
 });
 async function append(key){
  const meta=C.meshes[key];
  const geom=await extra(key,read);
  if(key==='liner'){
   add('liner',geom,materialB('lining'),fromBlender);return
  }
  if(key==='waistPatch'||key==='pleat'||C.belt.includes(key)){
   const mats=meta.groups.map(([k])=>materialB(k));
   if(key==='waistPatch'){
    await joinCarrier(geom,await raw,read,true);
    await applyChange('patchTint',geom,mats,fromBlender,read)
   }
   add(key,geom,mats,fromBlender);
   return
  }
  if(key==='upper')await joinCarrier(geom,await raw,read);
  const mats=meta.groups.map(([k])=>key==='upper'?materialB(C.upperB[k]):existingMaterial(k));
  add(key,geom,mats,fromBlender)
 }
 const groups=[
  [['waistPatch','pleat',...C.belt],'已核对腰际分区与独立内折片'],
  [['upper','liner'],'已核对上衣与袖里'],
  [Object.keys(C.meshes).filter(k=>!['cloth','liner','upper','waistPatch','pleat',...C.belt].includes(k)),'已核对披肩、领带和胸扣']
 ];
 await Promise.all([host,hands,...groups.map(async ([keys,label])=>{
   await Promise.all(keys.map(append));step(label)
 })]);
 const total=all.reduce((n,m)=>n+m.mesh.geometry.index.count/3,0);
 verify(total===C.triangles.C25B&&total===C.triangles.C25C,'两版三角面');
 if(crypto.subtle){
  const w=new Float32Array(C.change.corners);
  let cursor=0;
  for(const k of ['hostTint','patchTint']){
   const edited=all.find(x=>x.id===k);
   if(!edited)continue;
   const f=edited.mesh.geometry.attributes.pleatWeight.array;
   w.set(f,cursor);cursor+=f.length
  }
  verify(cursor===w.length&&await sha(w)===C.change.sorted_weights_sha256,'原始角点权重')
 }
 progress(7,'准备正交视图')
}

const $=k=>document.getElementById(k);
export function renderReview(Renderer=T.WebGLRenderer,load=prepare){
 const stage=$('stage'),scene=new T.Scene();
 const camera=new T.OrthographicCamera(-1,1,1,-1,.005,12);
 const renderer=new Renderer({alpha:true,antialias:true,powerPreference:'high-performance'});
 const canvas=renderer.domElement;
 stage.prepend(canvas);
 canvas.setAttribute('aria-label','可旋转的红魔校服无头身体');
 canvas.addEventListener('webglcontextlost',e=>{e.preventDefault();failure(Error('图形资源暂时不足，请刷新窗口'))});
 renderer.shadowMap.enabled=true;
 renderer.shadowMap.type=T.PCFSoftShadowMap;
 renderer.shadowMap.autoUpdate=false;
 const controls=new OrbitControls(camera,canvas);
 controls.enableDamping=false;controls.screenSpacePanning=true;controls.zoomToCursor=true;
 controls.zoomSpeed=.93;controls.minZoom=.060;controls.maxZoom=44;

 scene.add(new T.HemisphereLight(0xfffdfb,0xe9ebff,1.64));
 const rig=[[[1.05,-.84,.87],1.72],[[.94,.8,-.05],.69],[[-.95,.42,.91],1.18],[[-1.06,-.62,-.11],.73]];
 for(const [i,[p,k]] of rig.entries()){
  const light=new T.DirectionalLight(0xffffff,k);
  light.target.position.copy(vec([.022,0,.52]));
  light.position.copy(light.target.position).add(vec(p));
  if(i===0){
   light.castShadow=true;
   const a=light.shadow;
   a.mapSize.setScalar(Math.min(renderer.capabilities.maxTextureSize,3072));
   Object.assign(a.camera,{left:-.61,right:.61,top:.61,bottom:-.61,near:.15,far:3.1});
   a.camera.updateProjectionMatrix();
   a.bias=-.00007;a.normalBias=.00022;a.intensity=.7;
  }
  scene.add(light,light.target)
 }
 const params=new URLSearchParams(location.search);
 const route=params.get('shot')||location.hash.slice(1).split('/')[0];
 const initialShot=route;
 let version=params.get('version')==='C25B'?'C25B':'C25C';
 let preset='waist',free=false,ready=false,pending=false;
 const available=Object.keys(cameras).filter(k=>C.shots[k]);
 function draw(){
  if(!ready||pending)return;
  pending=true;
  requestAnimationFrame(()=>{
   pending=false;
   try{
    renderer.render(scene,camera);
    if(!$('loading').hidden)$('loading').hidden=true;
   }catch(e){ready=false;failure(e)}
  })
 }
 function selected(id,key){
  for(const b of $(id).querySelectorAll('button[data-id]'))b.setAttribute('aria-pressed',b.dataset.id===key)
 }
 function syncHeader(){
  $('tag').textContent=version+'　'+(free?'自由视角':cameras[preset]);
  selected('versions',version);selected('views',free?'':preset);selected('closeups',free?'':preset)
 }
 function display(){
  for(const item of all)item.mesh.material=version==='C25C'?item.renewed:item.mat;
  if(ready)$('summary').textContent=C.triangles.C25C.toLocaleString('en-US')+' 个三角面';
  syncHeader();draw()
 }
 let viewport='';
 function size(){
  const width=Math.max(1,stage.clientWidth),height=Math.max(1,stage.clientHeight);
  const c=C.shots[preset], [w,h]=c.px;
  const unit=c.ortho/Math.max(w,h);
  const worldPerPixel=Math.max(unit*w/width,unit*h/height);
  camera.left=-(camera.right=width*worldPerPixel/2);
  camera.bottom=-(camera.top=height*worldPerPixel/2);
  camera.updateProjectionMatrix();
  const ratio=Math.min(1.45,window.devicePixelRatio||1),next=[width,height,ratio].join('/');
  if(viewport!==next){
   viewport=next;
   renderer.setDrawingBufferSize(width,height,ratio)
  }
  draw()
 }
 function focus(k){
  const c=C.shots[k];
  preset=k;free=false;
  controls.target.copy(vec(c.target));camera.position.copy(vec(c.pos));camera.zoom=1;
  size();controls.update();display()
 }
 function compare(v){version=v;display()}
 function reset(){focus('waist')}
 const angleViews=['waist','trim','overall','coat','m45','p45','m90','p90','back','rear45'];
 function makeButton(parent,id,text,handler){
  const el=document.createElement('button');
  el.type='button';el.dataset.id=id;el.textContent=text;el.onclick=handler;$(parent).appendChild(el)
 }
 for(const k of available)makeButton(angleViews.includes(k)?'views':'closeups',k,cameras[k],()=>focus(k));
 for(const b of $('versions').children)b.onclick=()=>compare(b.dataset.id);
 $('home').onclick=reset;
 function zoom(factor){
  camera.zoom=T.MathUtils.clamp(camera.zoom*factor,controls.minZoom,controls.maxZoom);
  camera.updateProjectionMatrix();controls.update();free=true;syncHeader();draw()
 }
 $('plus').onclick=()=>zoom(1.33);$('minus').onclick=()=>zoom(1/1.33);
 controls.addEventListener('change',draw);
 controls.addEventListener('start',()=>{free=true;syncHeader()});
 new ResizeObserver(size).observe(stage);
 window.addEventListener('keydown',e=>{
  if(e.altKey||e.metaKey||e.ctrlKey||e.defaultPrevented||e.repeat)return;
  const key=e.key.toLowerCase();
  if(key==='a'||key==='b')compare(key==='a'?'C25B':'C25C');
  else if(key==='0')reset();
  else if(key==='+'||key==='=')zoom(1.33);
  else if(key==='-')zoom(1/1.33);
  else if(/^[1-9]$/.test(key))focus(angleViews[Number(key)-1]);
  else return;
  e.preventDefault()
 });
 focus(available.includes(initialShot)?initialShot:'waist');
 async function browserLayer(k){
  const tag=$(k),bytes=tag.textContent;
  tag.remove();
  return loadLayer(k,bytes)
 }
 return load(browserLayer,(step,msg)=>{
  $('loadingMessage').textContent=msg;
  $('meter').value=step
 }).then(()=>{
  for(const item of all)scene.add(item.mesh);
  ready=true;
  renderer.shadowMap.needsUpdate=true;
  display()
 }).catch(failure)
}
function failure(error){
 const div=$('loading');
 div.hidden=false;
 $('meter').hidden=true;
 $('loadingMessage').textContent='无法显示高模。'+error.message;
 $('access').hidden=false;
 console.error(error)
}
if(typeof document!=='undefined')try{renderReview()}catch(e){failure(e)}



