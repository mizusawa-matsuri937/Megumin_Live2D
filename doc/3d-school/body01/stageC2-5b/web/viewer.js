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
const clay=new T.MeshStandardMaterial({color:0xbac2cb,roughness:.76});
export const all=[];
const scopes={
 all:['整套','belt'],
 waist:['腰带整件','belt',...C.belt],
 bare:['取下腰带','waist'],
 strap:['皮带','belt','waist_strap'],
 tab:['折衬','side','waist_tab'],
 hardware:['银扣','buckle','waist_frame','waist_pin'],
 frame:['银框','buckle','waist_frame'],
 pin:['扣针','buckle','waist_pin'],
 pleat:['裙摆内折片','trim','pleat'],
 collar:['翻领','upper','collar'],
 tie:['领带与结','upper','stand','knot','blade'],
 mantle:['披肩组','upper','mantle','binding','cord','gold','seat','tailR','tailL'],
 cord:['编绳','upper','cord'],
 gold:['胸扣','upper','gold','seat'],
 tails:['双垂带','upper','tailR','tailL']
};
const cameras={
 overall:'全身',m45:'右 45°',m90:'右 90°',back:'背面',rear45:'左后斜',p90:'左 90°',p45:'左 45°',
 belt:'腰带正面',buckle:'腰扣',side:'扣件侧面',waist:'腰间',upper:'上身',coat:'外套',trim:'裙摆',skin:'袜口',legs:'双腿',knees:'膝盖',boots:'长靴',laces:'系绳',sole:'鞋底'
};
export function visible(item,version,scope){
 if(item.set!=='shared'&&item.set!==version)return false;
 if(scope==='all')return true;
 if(scope==='bare')return !C.belt.includes(item.id);
 return scopes[scope].includes(item.id,2);
}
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
function add(id,set,geometry,mat,transform,renewed=mat){
 if(!geometry.boundingSphere)geometry.computeBoundingSphere();
 const mesh=new T.Mesh(geometry,mat);
 mesh.name=C.meshes[id]?.label||id;
 mesh.matrixAutoUpdate=false;
 mesh.matrix.copy(transform);
 mesh.matrixWorldNeedsUpdate=true;
 mesh.castShadow=!/^(hand|glove)/.test(id);
 mesh.receiveShadow=true;
 all.push({id,set,mesh,mat,renewed})
}
async function original(data){
 const file=await new GLTFLoader().setMeshoptDecoder(MeshoptDecoder).parseAsync(data,'');
 const objects=[];
 file.scene.traverse(o=>{if(o.isMesh)objects.push(o)});
 file.scene.updateMatrixWorld(true);
 verify(objects.length===1&&objects[0].material.map?.image?.width===4096,'GLB');
 return objects[0]
}
async function replaceHost(source,oldBits,kept,zones){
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
 add('body','C25',buffer(original),source.material,source.matrixWorld);
 const host=buffer(current),mats=[];
 offset=0;
 for(const [k,n] of keys){
  if(!n)continue;
  host.addGroup(offset,3*n,mats.length);offset+=3*n;
  mats.push(materialB(k))
 }
 add('bodyB','C25B',host,mats,source.matrixWorld)
}
function phasedMaterial(key,blend){
 const id=key+(blend?'-edge':'');
 if(colors.has(id))return colors.get(id);
 const m=new T.MeshPhysicalMaterial(C.palette[key]);
 // Match Blender's original linear colour and RM response at the four seams.
 // These fixed attributes are functions of position on the original mesh only.
 if(blend){
  m.customProgramCacheKey=()=>'c25-join';
  m.onBeforeCompile=shader=>{
   const vary='varying vec3 joinTone;\nvarying vec3 joinFinish;\n';
   shader.vertexShader=vary+'attribute vec3 previousRGB;\nattribute vec3 previousRMW;\n'+shader.vertexShader
     .replace('#include <begin_vertex>','#include <begin_vertex>\njoinTone=previousRGB; joinFinish=previousRMW;');
   const physical=T.ShaderChunk.lights_physical_fragment.replace(
       'float specularIntensityFactor = specularIntensity;',
       'float specularIntensityFactor = mix(specularIntensity,1.0,joinFinish.z);');
   shader.fragmentShader=vary+shader.fragmentShader
     .replace('#include <color_fragment>','#include <color_fragment>\ndiffuseColor.rgb=mix(diffuseColor.rgb,joinTone,joinFinish.z); totalEmissiveRadiance*=(1.0-joinFinish.z);')
     .replace('#include <metalnessmap_fragment>','#include <metalnessmap_fragment>\nroughnessFactor=mix(roughnessFactor,joinFinish.x,joinFinish.z); metalnessFactor=mix(metalnessFactor,joinFinish.y,joinFinish.z);')
     .replace('#include <lights_physical_fragment>',physical);
  }
 }
 colors.set(id,m);
 return m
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
 if(waist)return;
 const a=new T.InterleavedBuffer(new Float32Array(await read('join')),6);
 verify(a.count===n.count,'色彩过渡');
 g.setAttribute('previousRGB',new T.InterleavedBufferAttribute(a,3,0));
 g.setAttribute('previousRMW',new T.InterleavedBufferAttribute(a,3,3));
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
  add('hand'+sd,'shared',g,m,fromBlender.clone().multiply(matrix(C.matrix[sd].hand)).multiply(toBlender));
  add('glove'+sd,'shared',glove,fabric,fromBlender.clone().multiply(matrix(C.matrix[sd].glove)))
 }
}
export async function prepare(read,progress){
 await MeshoptDecoder.ready;
 progress(1,'并行解码校服、双手与 4K 贴图');
 let done=1;
 const step=t=>progress(++done,t);
 const raw=read('origBody').then(original);
 const hands=appendHands(read).then(()=>step('已核对双手、手套与腕口'));
 const host=Promise.all([raw,read('kept'),read('kept25'),read('zonesB')]).then(async ([data,old,kept,zones])=>{
  if(!data.geometry.boundingSphere)data.geometry.computeBoundingSphere();
  await replaceHost(data,new Uint8Array(old),new Uint8Array(kept),new Uint8Array(zones));
  step('已核对腰部裁切与全身材质分区')
 });
 async function append(key){
  const meta=C.meshes[key];
  const geom=await extra(key,read);
  if(key==='liner'){
   add('liner','shared',geom,new T.MeshStandardMaterial({color:0x822846,roughness:.79}),fromBlender,materialB('lining'));
   return
  }
  if(key==='waistPatch'||key==='pleat'||C.belt.includes(key)){
   if(key==='waistPatch')await joinCarrier(geom,await raw,read,true);
   add(key,'C25B',geom,meta.groups.map(([k])=>materialB(k)),fromBlender);
   return
  }
  const upper=key==='upper';
  if(upper)await joinCarrier(geom,await raw,read);
  const mats=meta.groups.map(([k])=>phasedMaterial(k,upper));
  const now=upper?meta.groups.map(([k])=>materialB(C.upperB[k])):mats;
  add(key,'shared',geom,mats,fromBlender,now)
 }
 const groups=[
  [['waistPatch','pleat',...C.belt],'已核对腰带、银框、扣针和裙摆内折片'],
  [['upper','liner'],'已核对上衣与袖里'],
  [Object.keys(C.meshes).filter(k=>!['cloth','liner','upper','waistPatch','pleat',...C.belt].includes(k)),'已核对领带、披肩与胸扣']
 ];
 await Promise.all([host,hands,...groups.map(async ([keys,label])=>{
   await Promise.all(keys.map(append));step(label)
 })]);
 for(const v of ['C25','C25B']){
  const count=all.reduce((n,m)=>n+(visible(m,v,'all')?m.mesh.geometry.index.count/3:0),0);
  verify(count===C.triangles[v],v+' 三角面')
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
 const initialShot=route.replace(/_clay$/,'');
 let version=params.get('version')==='C25'?'C25':'C25B',mode=params.get('mode')==='clay'||route.endsWith('_clay')?'clay':'pbr';
 let scope='all',preset='belt',free=false,ready=false,pending=false;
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
  const isolated=scope!=='all'&&scope!=='bare';
  $('tag').textContent=version+'　'+(free?'自由视角':cameras[preset])+(scope==='all'?'':'　/　'+scopes[scope][0]);
  $('scopeInfo').textContent=isolated?'当前仅显示所选部件':scope==='bare'?'已取下腰带，保留腰部补面':'角色左右按自身方向标注';
  const white=mode==='clay'&&['belt','buckle','side'].includes(preset);
  $('plates').href='index.html#'+preset+(white?'_clay':'')+'/pair';
  $('plates').title='查看 Blender 的'+cameras[preset]+(white?'白模':'材质')+'对照';
  selected('versions',version);selected('mode',mode);
  selected('parts',scope);selected('views',free?'':preset);selected('closeups',free?'':preset)
 }
 let shadowVisibility='';
 function display(){
  let count=0;
  let key='';
  for(const item of all){
   const m=item.mesh;
   m.visible=visible(item,version,scope);
   if(!m.visible)continue;
   key+=item.id+'/';
   m.material=mode==='clay'?clay:version==='C25B'?item.renewed:item.mat;
   count+=m.geometry.index.count/3
  }
  if(ready)$('summary').textContent=count.toLocaleString('en-US')+' 个三角面';
  if(ready&&shadowVisibility!==key){
   renderer.shadowMap.needsUpdate=true;
   shadowVisibility=key
  }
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
 function isolated(){return scope!=='all'&&scope!=='bare'}
 function framePart(){
  if(!isolated())return;
  const bounds=new T.Box3();
  for(const k of scopes[scope].slice(2)){
   const {min,max}=C.meshes[k];
   bounds.union(new T.Box3(new T.Vector3(...min),new T.Vector3(...max)).applyMatrix4(fromBlender));
  }
  const center=bounds.getCenter(new T.Vector3());
  camera.position.add(center.clone().sub(controls.target));controls.target.copy(center);
  const a=bounds.applyMatrix4(new T.Matrix4().makeRotationFromQuaternion(camera.quaternion.clone().invert())).getSize(new T.Vector3());
  const fit=1.74*Math.min(camera.right/a.x,camera.top/a.y);
  camera.zoom=T.MathUtils.clamp(fit,controls.minZoom,controls.maxZoom);
  camera.updateProjectionMatrix();controls.update()
 }
 function focus(k,hold=false){
  if(!hold&&isolated()&&(!angleViews.includes(k)||k==='overall'))scope='all';
  const c=C.shots[k];
  preset=k;free=false;
  controls.target.copy(vec(c.target));camera.position.copy(vec(c.pos));camera.zoom=1;
  size();controls.update();framePart();display()
 }
 function compare(v){
  version=v;scope='all';display()
 }
 function inspect(k){
  const before=isolated();
  scope=k;
  if(k!=='all')version='C25B';
  if(isolated()||before)focus(scopes[k][1],true);else display()
 }
 function selectMaterial(m){mode=m;display()}
 function reset(){scope='all';focus('belt')}
 const angleViews=['overall','m45','m90','back','rear45','p90','p45'];
 function makeButton(parent,id,text,handler){
  const el=document.createElement('button');
  el.type='button';el.dataset.id=id;el.textContent=text;el.onclick=handler;$(parent).appendChild(el)
 }
 for(const k of available)makeButton(angleViews.includes(k)?'views':'closeups',k,cameras[k],()=>focus(k));
 for(const [k,[text]] of Object.entries(scopes))makeButton('parts',k,text,()=>inspect(k));
 for(const b of $('mode').children)b.onclick=()=>selectMaterial(b.dataset.id);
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
  if(key==='a'||key==='b')compare(key==='a'?'C25':'C25B');
  else if(key==='w')selectMaterial(mode==='pbr'?'clay':'pbr');
  else if(key==='0')reset();
  else if(key==='+'||key==='=')zoom(1.33);
  else if(key==='-')zoom(1/1.33);
  else if(key==='escape'&&isolated())inspect('all');
  else if(/^[1-7]$/.test(key))focus(angleViews[Number(key)-1]);
  else return;
  e.preventDefault()
 });
 focus(available.includes(initialShot)?initialShot:'belt');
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
  const part=params.get('part');
  if(Object.hasOwn(scopes,part)&&part!=='all')inspect(part);else display()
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


