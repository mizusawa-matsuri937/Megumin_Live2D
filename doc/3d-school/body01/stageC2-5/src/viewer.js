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
  all:['整套','front'],
  inner:['去掉披肩组','front','upper','collar','stand','knot','blade'],
  collar:['翻领','collar','collar'],
  tie:['领带与结','tie','stand','knot','blade'],
  mantle:['披肩组','front','mantle','binding','cord','gold','seat','tailR','tailL'],
  cord:['编绳','front','cord'],
  gold:['圆扣','clasp','gold','seat'],
  tails:['双垂带','clasp','tailR','tailL']
};
const cameras={
 front:'正面',m45:'右 45°',m90:'右 90°',back:'背面',rear45:'左后斜',p90:'左 90°',p45:'左 45°',top:'俯视',under:'仰视',
 overall:'全身',collar:'翻领',knot:'领带结',tie:'领带',tip:'带尖',clasp:'胸扣',braid:'编绳',fold:'肩褶'
};
export function visible(item,version,scope){
 if(version==='C24')return item.set==='shared'||item.set==='C24';
 if(item.set==='C24')return false;
 if(scope==='all')return true;
 if(scope==='inner'&&item.set==='shared')return true;
 return scopes[scope].includes(item.id,2);
}
function verify(ok,what){if(!ok)throw Error('数据校验未通过 · '+what)}
async function sha(a){
 return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',a)),b=>b.toString(16).padStart(2,'0')).join('')
}
export async function loadLayer(key,source){
 const info=C.layers[key];
 verify(info&&source.length%4===0,key);
 const n=source.length/4*3-(source.endsWith('==')?2:source.endsWith('=')?1:0);
 const result=new Uint8Array(n);
 for(let i=0,o=0;i<source.length;i+=262144){
  const str=atob(source.slice(i,i+262144));
  for(let j=0;j<str.length;j++)result[o++]=str.charCodeAt(j)
 }
 let b=result.buffer;
 if(info.gz)b=await new Response(new Blob([b]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer();
 verify(b.byteLength===info.size&&(!crypto.subtle||await sha(b)===info.sha),key);
 return b
}
function add(id,set,geometry,mat,transform){
 if(!geometry.boundingSphere)geometry.computeBoundingSphere();
 const mesh=new T.Mesh(geometry,mat);
 mesh.name=C.meshes[id]?.label||id;
 mesh.matrixAutoUpdate=false;
 mesh.matrix.copy(transform);
 mesh.matrixWorldNeedsUpdate=true;
 mesh.castShadow=set!=='shared'||id==='body';
 mesh.receiveShadow=true;
 all.push({id,set,mesh,mat})
}
async function original(data){
 const file=await new GLTFLoader().setMeshoptDecoder(MeshoptDecoder).parseAsync(data,'');
 const objects=[];
 file.scene.traverse(o=>{if(o.isMesh)objects.push(o)});
 file.scene.updateMatrixWorld(true);
 verify(objects.length===1&&objects[0].material.map?.image?.width===4096,'GLB');
 return objects[0]
}
function replacedBody(source,oldBits,newBits){
 const tri=C.triangles;
 const idx=source.geometry.index.array;
 verify(idx.length===3*tri.C01,'C01 原件');
 const shared=new Uint32Array(tri.retained*3),prev=new Uint32Array(tri.removed*3);
 let s=0,p=0;
 for(let i=0,j=0;i<tri.C01;i++,j+=3){
  const bit=1<<(i&7);
  if(newBits[i>>3]&bit){
   shared[s++]=idx[j];shared[s++]=idx[j+1];shared[s++]=idx[j+2]
  }else if(oldBits[i>>3]&bit){
   prev[p++]=idx[j];prev[p++]=idx[j+1];prev[p++]=idx[j+2]
  }
 }
 verify(s===shared.length&&p===prev.length,'上衣裁切');
 for(const [name,set,index] of [['body','shared',shared],['oldTop','C24',prev]]){
  const g=new T.BufferGeometry();
  for(const [k,v] of Object.entries(source.geometry.attributes))g.setAttribute(k,v);
  g.setIndex(new T.BufferAttribute(index,1));
  add(name,set,g,source.material,source.matrixWorld)
 }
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
 const v=new Float32Array(await read(key+'V')),f=new Uint32Array(await read(key+'F'));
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
async function joinCarrier(g,source,read){
 const seam=new Uint32Array(await read('joint'));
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
 verify(seam.length===C.seams.original*2&&maxErr<2e-7,'四处原接缝');
 const a=new T.InterleavedBuffer(new Float32Array(await read('join')),6);
 verify(a.count===n.count,'色彩过渡');
 g.setAttribute('previousRGB',new T.InterleavedBufferAttribute(a,3,0));
 g.setAttribute('previousRMW',new T.InterleavedBufferAttribute(a,3,3));
}
async function appendHands(read){
 const raw=await original(await read('origHand')),g=raw.geometry,atr=g.attributes;
 const ns=new Float32Array(atr.normal.count*3);
 for(let i=0;i<atr.normal.count;i++){
  ns[3*i]=atr.normal.getX(i);ns[3*i+1]=atr.normal.getY(i);ns[3*i+2]=atr.normal.getZ(i)
 }
 const [pos,normal]=taper(atr.position.array,ns,new Float64Array(await read('taper')));
 verify(!crypto.subtle||(await sha(pos)===C.positions&&await sha(normal)===C.normals),'H02-S 坐标与法线');
 g.setAttribute('position',new T.BufferAttribute(pos,3));g.setAttribute('normal',new T.BufferAttribute(normal,3));g.computeBoundingSphere();
 const m=raw.material;
 m.normalScale.set(.22,.22);m.metalness=0;m.roughness=.746;m.roughnessMap=null;m.metalnessMap=null;
 const vecs=v=>'vec3('+v.map(n=>n.toFixed(8)).join(',')+')'
 const bias=C.skin.add_at_0.map((x,i)=>x+(C.skin.add_at_1[i]-x)*C.weight);
 m.onBeforeCompile=shader=>{
  shader.fragmentShader=shader.fragmentShader.replace('#include <map_fragment>','#include <map_fragment>\nvec3 handRGB=min(vec3(1.0),diffuseColor.rgb*'+vecs(C.skin.gain)+'+'+vecs(bias)+'); diffuseColor.rgb=handRGB*'+C.scale.toFixed(5)+'; totalEmissiveRadiance=handRGB*0.30;')
 };
 const glove=await extra('cloth',read),w=new Uint8Array(await read('colors'));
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
 progress(1,'解码校服与原始 4K 贴图');
 const raw=await original(await read('origBody'));
 replacedBody(raw,new Uint8Array(await read('kept')),new Uint8Array(await read('kept25')));
 add('liner','shared',await extra('liner',read),new T.MeshStandardMaterial({color:0x822846,roughness:.79}),fromBlender);
 progress(2,'核对上衣与袖口、颈根的接缝');
 for(const [key,meta] of Object.entries(C.meshes)){
  if(!meta.groups.length)continue;
  if(key==='collar')progress(3,'还原翻领、领带与披肩');
  if(key==='cord')progress(4,'还原编绳、垂带与胸扣');
  const geom=await extra(key,read);
  if(key==='upper')await joinCarrier(geom,raw,read);
  const mats=meta.groups.map(([k])=>phasedMaterial(k,key==='upper'));
  add(key,'C25',geom,mats,fromBlender)
 }
 progress(5,'校验 H02-S 双手与 G02 手套');
 await appendHands(read);
 for(const name of ['C24','C25']){
  const count=all.reduce((n,m)=>n+(visible(m,name,'all')?m.mesh.geometry.index.count/3:0),0);
  verify(count===C.triangles[name],name+' 三角面')
 }
 progress(6,'准备正交视图')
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
  light.target.position.copy(vec([.036,0,.817]));
  light.position.copy(light.target.position).add(vec(p));
  if(i===0){
   light.castShadow=true;
   const a=light.shadow;
   a.mapSize.setScalar(Math.min(renderer.capabilities.maxTextureSize,2048));
   Object.assign(a.camera,{left:-.38,right:.38,top:.38,bottom:-.38,near:.15,far:3.1});
   a.camera.updateProjectionMatrix();
   a.bias=-.00007;a.normalBias=.00022;a.intensity=.7;
  }
  scene.add(light,light.target)
 }
 const params=new URLSearchParams(location.search);
 const initialShot=params.get('shot')||location.hash.slice(1);
 let version=params.get('version')==='C24'?'C24':'C25',mode=params.get('mode')==='clay'?'clay':'pbr';
 let scope='all',preset='front',free=false,ready=false,pending=false;
 const available=Object.keys(cameras).filter(k=>C.shots[k]);
 function draw(){
  if(!ready||pending)return;
  pending=true;
  requestAnimationFrame(()=>{
   pending=false;
   renderer.render(scene,camera);
   if(!$('loading').hidden)$('loading').hidden=true;
  })
 }
 function selected(id,key){
  for(const b of $(id).querySelectorAll('button[data-id]'))b.setAttribute('aria-pressed',b.dataset.id===key)
 }
 function syncHeader(){
  const isolated=scope!=='all'&&scope!=='inner';
  $('tag').textContent=version+'　'+(free?'自由视角':cameras[preset])+(scope==='all'?'':'　/　'+scopes[scope][0]);
  $('scopeInfo').textContent=isolated?'当前仅显示所选部件':scope==='inner'?'隐藏了披肩、编绳、圆扣和双垂带':'角色左右按自身方向标注';
  selected('versions',version);selected('mode',mode);
  selected('parts',scope);selected('views',free?'':preset);selected('closeups',free?'':preset)
 }
 function display(renew=true){
  let count=0;
  for(const item of all){
   const m=item.mesh;
   m.visible=visible(item,version,scope);
   if(!m.visible)continue;
   m.material=mode==='clay'?clay:item.mat;
   count+=m.geometry.index.count/3
  }
  if(ready)$('summary').textContent=count.toLocaleString('en-US')+' 个三角面';
  if(renew)renderer.shadowMap.needsUpdate=true;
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
 function isolated(){return scope!=='all'&&scope!=='inner'}
 function framePart(){
  if(!isolated())return;
  const bounds=new T.Box3();
  for(const k of scopes[scope].slice(2)){
   const {min,max}=C.meshes[k];
   bounds.union(new T.Box3(new T.Vector3(...min),new T.Vector3(...max)).applyMatrix4(fromBlender));
  }
  const center=bounds.getCenter(new T.Vector3()),radius=bounds.getSize(new T.Vector3()).length()/2;
  camera.position.add(center.clone().sub(controls.target));controls.target.copy(center);
  const fit=.88*Math.min(camera.right,camera.top)/radius;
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
  if(k!=='all')version='C25';
  if(isolated()||before)focus(scopes[k][1],true);else display()
 }
 function selectMaterial(m){mode=m;display(false)}
 function reset(){scope='all';focus('front')}
 const angleViews=['front','m45','m90','back','rear45','p90','p45','top','under','overall'];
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
  if(key==='a'||key==='b')compare(key==='a'?'C24':'C25');
  else if(key==='w')selectMaterial(mode==='pbr'?'clay':'pbr');
  else if(key==='0')reset();
  else if(key==='+'||key==='=')zoom(1.33);
  else if(key==='-')zoom(1/1.33);
  else if(key==='escape'&&isolated())inspect('all');
  else if(/^[1-9]$/.test(key))focus(angleViews[Number(key)-1]);
  else return;
  e.preventDefault()
 });
 focus(available.includes(initialShot)?initialShot:'front');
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

