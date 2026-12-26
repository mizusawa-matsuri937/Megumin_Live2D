import * as T from 'three';
import {OrbitControls} from 'three/addons/controls/OrbitControls.js';
import {GLTFLoader} from 'three/addons/loaders/GLTFLoader.js';
import {MeshoptDecoder} from 'three/addons/libs/meshopt_decoder.module.js';
import {taper} from './field.mjs';
const C=__SETTINGS__,$=id=>document.getElementById(id),stage=$('stage'),progress=$('progress');
const blender=new T.Matrix4().makeRotationX(-Math.PI/2),inv=blender.clone().invert(),mat=rows=>new T.Matrix4().set(...rows.flat());
const vec=([x,y,z])=>new T.Vector3(x,z,-y);
let renderer=new T.WebGLRenderer({antialias:true,alpha:true,powerPreference:'high-performance'});
renderer.setPixelRatio(Math.min(1.4,window.devicePixelRatio));
stage.prepend(renderer.domElement);
const scene=new T.Scene(),camera=new T.OrthographicCamera(-1,1,1,-1,.005,30);
const controls=new OrbitControls(camera,renderer.domElement);
controls.screenSpacePanning=true;controls.minZoom=.25;controls.maxZoom=20;controls.zoomSpeed=.95;
scene.add(new T.HemisphereLight(0xfffdfb,0xe9ebff,1.64));
for(const [p,k] of [[[1.05,-.84,.87],1.72],[[.94,.8,-.05],.69],[[-.95,.42,.91],1.18],[[-1.06,-.62,-.11],.73]]){
 const l=new T.DirectionalLight(0xffffff,k);l.position.copy(vec(p));scene.add(l)
}
let state='on',side='R',mode='pbr',preset='hand',ready=false,dirty=false;
const all=[],solid=new T.MeshStandardMaterial({color:0xbac2cb,roughness:.75});
function object(g,m,matrix,group){
 const ob=new T.Mesh(g,m);ob.matrixAutoUpdate=false;ob.matrix.copy(matrix);ob.matrixWorldNeedsUpdate=true;
 all.push({ob,m,group});scene.add(ob)
}
function update(){
 if(!ready||dirty)return;
 dirty=true;requestAnimationFrame(()=>{dirty=false;renderer.render(scene,camera)})
}
function buttons(group,val){
 for(const b of $(group).children)b.setAttribute('aria-pressed',b.dataset.id===val)
}
const label={old:'C01 原手',on:'H02-S ＋ G02',off:'H02-S 裸手',shell:'G02 手套'};
function display(){
 let faces=0
 for(const {ob,m,group} of all){
  ob.visible=group==='old'?state==='old':group==='body'?['on','off'].includes(state):group==='hand'?['on','off'].includes(state):['on','shell'].includes(state);
  if(ob.visible){faces+=ob.geometry.index.count/3;ob.material=mode==='matte'?solid:m}
 }
 if(ready)$('summary').textContent=faces.toLocaleString('en-US')+' 个三角面  ·  原比例'
 $('tag').textContent=label[state]+(wide[preset]?'　'+wide[preset]:'　'+(side==='R'?'右':'左')+'手 / '+near[preset]);
 buttons('mode',mode);buttons('layers',state);buttons('side',side);update()
}
const near={hand:'手背',palm:'掌心',dorsal:'正对手背',detail:'指甲',thumb:'虎口',profile:'侧面',cuff:'腕口',interior:'袖里',ends:'指尖仰视'}
const wide={front:'全身',right45:'右 45°',left45:'左 45°',back:'背面'}
function shot(){return C.shots[wide[preset]?preset:preset+side]}
function size(){
 let a=stage.clientWidth,b=stage.clientHeight,r=a/b;
 const {scale,pixels:[w,h]}=shot();
 let unit=scale/Math.max(w,h),height=Math.max(h*unit,w*unit/r);
 camera.left=-(camera.right=height*r/2);camera.bottom=-(camera.top=height/2);
 camera.updateProjectionMatrix();renderer.setSize(a,b,false);update()
}
function focus(key){
 preset=key;let c=shot();
 controls.target.copy(vec(c.target));camera.position.copy(vec(c.position));camera.zoom=1;size();controls.update();
 buttons('close',key);buttons('wide',key);display()
}
for(let [k,l] of Object.entries({...near,...wide})){
 let b=document.createElement('button');b.textContent=l;b.dataset.id=k;b.onclick=()=>focus(k);$(wide[k]?'wide':'close').append(b)
}
for(const b of $('layers').children)b.onclick=()=>{state=b.dataset.id;display()}
for(const b of $('mode').children)b.onclick=()=>{mode=b.dataset.id;display()}
for(const b of $('side').children)b.onclick=()=>{side=b.dataset.id;focus(wide[preset]?'hand':preset)}
window.addEventListener('resize',size);
controls.addEventListener('change',update)
controls.addEventListener('start',()=>{buttons('close','');buttons('wide','')});
window.addEventListener('keydown',e=>{
 if(e.altKey||e.ctrlKey||e.metaKey)return;
 const key=e.key.toLowerCase();
 if(key==='w')mode=mode==='pbr'?'matte':'pbr'
 if(key==='0')focus('hand')
 if(['a','b','n'].includes(key))state={a:'old',b:'on',n:'off'}[key];
 display()
});
async function hash(b){return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',b))).map(x=>x.toString(16).padStart(2,'0')).join('')}
async function bytes(id){
 const tag=$(id),meta=C.layers[id],src=tag.textContent;tag.remove();
 let arr=new Uint8Array(Math.floor(src.length*3/4)),j=0
 for(let i=0;i<src.length;i+=262144){let k=atob(src.slice(i,i+262144));for(let l=0;l<k.length;l++)arr[j++]=k.charCodeAt(l)}
 let buf=arr.buffer.slice(0,j)
 if(meta.gz)buf=await new Response(new Blob([buf]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer();
 if(buf.byteLength!==meta.size||(crypto.subtle&&await hash(buf)!==meta.sha))throw Error('数据校验失败 '+id);
 return buf
}
async function readMesh(id){
 const file=await new GLTFLoader().setMeshoptDecoder(MeshoptDecoder).parseAsync(await bytes(id),'');
 let mesh;file.scene.traverse(o=>{if(o.isMesh)mesh=o});file.scene.updateMatrixWorld(true)
 return mesh
}
async function extra(name){
 let v=new Float32Array(await bytes(name+'V')),f=new Uint32Array(await bytes(name+'F'));
 for(let i=1;i<f.length;i++)f[i]+=f[i-1];
 let geom=new T.BufferGeometry();geom.setAttribute('position',new T.BufferAttribute(v,3));geom.setIndex(new T.BufferAttribute(f,1));geom.computeVertexNormals();return geom
}
async function load(){
 await MeshoptDecoder.ready
 const first=await readMesh('origBody')
 object(first.geometry,first.material,first.matrixWorld,'old')
 const index=first.geometry.index.array,flags=new Uint8Array(await bytes('kept')),strip=new Uint32Array(4694268*3);
 let p=0;
 for(let i=0;i<index.length/3;i++){
  if(!(flags[i>>3]&(1<<(i&7))))continue;
  strip[p++]=index[3*i];strip[p++]=index[3*i+1];strip[p++]=index[3*i+2]
 }
 if(p!==strip.length)throw Error('原袖裁线')
 const b=new T.BufferGeometry();for(const [k,v] of Object.entries(first.geometry.attributes))b.setAttribute(k,v)
 b.setIndex(new T.BufferAttribute(strip,1));object(b,first.material,first.matrixWorld,'body')
 object(await extra('liner'),new T.MeshStandardMaterial({color:0x822846,roughness:.79}),blender,'body')
 progress.textContent='校验 H02-S 双手与手套…'
 const h=await readMesh('origHand'),g=h.geometry,atr=g.attributes,n=atr.normal,ns=new Float32Array(n.count*3);
 for(let i=0;i<n.count;i++){ns[3*i]=n.getX(i);ns[3*i+1]=n.getY(i);ns[3*i+2]=n.getZ(i)}
 const [pos,normal]=taper(atr.position.array,ns,new Float64Array(await bytes('taper')));
 if(crypto.subtle&&(await hash(pos)!==C.positions||await hash(normal)!==C.normals))throw Error('手部几何')
 g.setAttribute('position',new T.BufferAttribute(pos,3));g.setAttribute('normal',new T.BufferAttribute(normal,3));g.computeBoundingSphere()
 let m=h.material;m.normalScale.set(.22,.22);m.metalness=0;m.roughness=.746;m.roughnessMap=null;m.metalnessMap=null;
 const vecs=v=>'vec3('+v.map(x=>x.toFixed(8)).join(',')+')'
 const bias=C.skin.add_at_0.map((x,i)=>x+(C.skin.add_at_1[i]-x)*C.weight)
 m.onBeforeCompile=program=>{
  program.fragmentShader=program.fragmentShader.replace('#include <map_fragment>','#include <map_fragment>\nvec3 handRGB=min(vec3(1.0),diffuseColor.rgb*'+vecs(C.skin.gain)+'+'+vecs(bias)+'); diffuseColor.rgb=handRGB*'+C.scale.toFixed(5)+'; totalEmissiveRadiance=handRGB*0.30;')
 }
 const glove=await extra('cloth'),wgt=new Uint8Array(await bytes('colors')),col=new Float32Array(wgt.length*3),a=new T.Color(0x3a324b),z=new T.Color(0x686080)
 for(let i=0;i<wgt.length;i++){let v=wgt[i]/255;col[3*i]=a.r+(z.r-a.r)*v;col[3*i+1]=a.g+(z.g-a.g)*v;col[3*i+2]=a.b+(z.b-a.b)*v}
 glove.setAttribute('color',new T.BufferAttribute(col,3))
 let fabric=new T.MeshStandardMaterial({vertexColors:true,roughness:.76})
 for(let sd of ['R','L']){
  object(g,m,blender.clone().multiply(mat(C.matrix[sd].hand)).multiply(inv),'hand')
  object(glove,fabric,blender.clone().multiply(mat(C.matrix[sd].glove)),'glove')
 }
 if(all.reduce((n,k)=>n+(k.group==='old'?0:k.ob.geometry.index.count/3),0)!==16939696)throw Error('装配面数')
 ready=true;display();progress.hidden=true
}
focus('hand');load().catch(e=>{progress.textContent='加载异常　'+e.message+'　可用右上角查看 Blender 实渲';console.error(e)})
