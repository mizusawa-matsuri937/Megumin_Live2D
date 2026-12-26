import * as THREE from 'three';
import {OrbitControls} from 'three/addons/controls/OrbitControls.js';
import {GLTFLoader} from 'three/addons/loaders/GLTFLoader.js';
import {MeshoptDecoder} from 'three/addons/libs/meshopt_decoder.module.js';
const $=s=>document.getElementById(s),main=$('stage'),status=$('status');
const renderer=new THREE.WebGLRenderer({antialias:true,alpha:true,powerPreference:'high-performance'});
renderer.setPixelRatio(Math.min(1.55,window.devicePixelRatio));main.prepend(renderer.domElement);
const scene=new THREE.Scene(),cam=new THREE.OrthographicCamera(-1,1,1,-1,.005,20);
const controls=new OrbitControls(cam,renderer.domElement);
controls.minZoom=.45;controls.maxZoom=30;controls.screenSpacePanning=true;controls.zoomSpeed=1.1;
const hemi=new THREE.HemisphereLight(0xfffbf9,0xe6edff,1.64);scene.add(hemi);
for(const [pos,energy] of [[[1,1.15,.75],1.52],[[.8,.1,-1],.48],[[-1,.76,-.6],1.06],[[-1,.3,1],.6]]){
 const light=new THREE.DirectionalLight(0xffffff,energy);light.position.set(...pos);scene.add(light)
}
import {taper} from './field.mjs';
let base,thin,ready=false,queued=false,mode="pbr",comparison="ab",mats;
const shots=__SHOTS__;
let center=new THREE.Vector3(0,.49,0),height=.98;
const update=()=>{
 if(!ready||queued)return;
 queued=true;requestAnimationFrame(()=>{queued=false;draw()})
};
controls.addEventListener('change',update);
function draw(){
 const w=main.clientWidth,h=main.clientHeight;
 renderer.setScissorTest(true)
 let pairs=comparison==='ab'?[base,thin]:[comparison==='a'?base:thin];
 const width=w/pairs.length;
 for(const [i,ob] of pairs.entries()){
  base.visible=ob===base;thin.visible=ob===thin;
  renderer.setViewport(width*i,0,width,h);renderer.setScissor(width*i,0,width,h);
  renderer.render(scene,cam)
 }
 renderer.setScissorTest(false)
}
function size(){
 const w=main.clientWidth,h=main.clientHeight;
 const width=w/(comparison==='ab'?2:1);
 const k=Math.max(1.095,.608*h/width);
 cam.left=-(cam.right=k*.5*width/h);cam.bottom=-(cam.top=k/2);
 cam.updateProjectionMatrix();renderer.setSize(w,h,false);update()
}
window.addEventListener('resize',size);size();
function choose(i){
 const [label,a,b,zoom,px,py,pz]=shots[i],r=a*Math.PI/180,p=b*Math.PI/180;
 const target=new THREE.Vector3(px,pz,-py).multiplyScalar(height).add(center);
 controls.target.copy(target);cam.position.set(Math.cos(r)*Math.cos(p),Math.sin(p),-Math.sin(r)*Math.cos(p)).multiplyScalar(2*height).add(target);
 cam.zoom=zoom/height;cam.updateProjectionMatrix();controls.update();update();
 for(const [k,btn] of [...$('views').children].entries())btn.setAttribute('aria-pressed',k===i)
}
for(const [i,[title]] of shots.entries()){
 const b=document.createElement('button');b.textContent=title;b.onclick=()=>choose(i);$('views').append(b)
}
controls.addEventListener('start',()=>{for(const b of $('views').children)b.removeAttribute('aria-pressed')});
function material(m){
 mode=m;
 if(mats)base.material=thin.material=mats[m];
 for(const e of $('modes').children)e.setAttribute('aria-pressed',e.dataset.mode===m);
 update()
}
function layout(s){
 comparison=s;
 $('one').hidden=s==='b';$('two').hidden=s==='a';
 for(const e of $('models').children)e.setAttribute('aria-pressed',e.dataset.set===s)
 size()
}
for(const b of $('modes').children)b.onclick=()=>material(b.dataset.mode);
for(const b of $('models').children)b.onclick=()=>layout(b.dataset.set);
$('ref').onclick=()=>$('source').showModal();
window.onkeydown=e=>{
 if(e.metaKey||e.ctrlKey||e.altKey||$('source').open)return;
 let key=e.key.toLowerCase()
 if(/^[1-9]$/.test(key))choose(+key-1)
 if(key==='0')choose(0)
 if(key==='w')material(mode==='white'?'pbr':'white')
 if(['a','b','c'].includes(key))layout(key==='c'?'ab':key)
};
async function unpack(id,sha){
 const data=Uint8Array.from(atob($(id).textContent.trim()),c=>c.charCodeAt(0));
 $(id).remove();
 if(crypto.subtle&&await hash(data)!==sha)throw Error(id+' checksum');
 return data
}
async function hash(data){return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',data))).map(x=>x.toString(16).padStart(2,'0')).join('')}
async function start(){
 await MeshoptDecoder.ready;
 const [data,w]=await Promise.all([unpack('asset','__SHA__'),unpack('field','__FSHA__')])
 if(data.length!==__SIZE__)throw Error('Length mismatch')
 const gl=await new GLTFLoader().setMeshoptDecoder(MeshoptDecoder).parseAsync(data.buffer,'');
 const meshes=[];gl.scene.traverse(m=>{if(m.isMesh)meshes.push(m)});
 if(meshes.length!==1)throw Error('Unexpected meshes')
 base=meshes[0];
 const g=base.geometry;
 if(g.index.count!==3*__TRI__)throw Error('Unexpected triangles')
 scene.add(gl.scene);gl.scene.updateMatrixWorld(true);
 const bounds=new THREE.Box3().setFromObject(gl.scene,true);bounds.getCenter(center);height=bounds.max.y-bounds.min.y;
 const a=g.attributes.position,d=g.attributes.normal;
 const normals=new Float32Array(a.count*3);
 for(let i=0;i<a.count;i++){normals[i*3]=d.getX(i);normals[i*3+1]=d.getY(i);normals[i*3+2]=d.getZ(i)}
 const [p,n]=taper(a.array,normals,new Float64Array(w.buffer));
 if(crypto.subtle&&await hash(p)!=='__PSHA__')throw Error('H02-S vertex check');
 if(crypto.subtle&&await hash(n)!=='__NSHA__')throw Error('H02-S normal check');
 const ng=new THREE.BufferGeometry();ng.setIndex(g.index);
 ng.setAttribute('position',new THREE.BufferAttribute(p,3));ng.setAttribute('normal',new THREE.BufferAttribute(n,3));ng.setAttribute('uv',g.attributes.uv)
 thin=base.clone(false);thin.geometry=ng;thin.name='H02-S';base.parent.add(thin);
 const pbr=base.material;
 mats={pbr,white:new THREE.MeshStandardMaterial({color:0xbac2ce,roughness:.75,side:pbr.side}),base:new THREE.MeshBasicMaterial({map:pbr.map,side:pbr.side})};
 ready=true;choose(0);material(mode);layout(comparison);draw();
 status.hidden=true;
 $('info').textContent='各 4,915,652 面  ·  4K  ·  '+(crypto.subtle?'顶点与法线校验通过':'离线三维对照');
}
choose(0);start().catch(e=>{console.error(e);status.textContent='加载失败　'+e.message});

