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
let model,meshes=[],ready=false,queued=false,mode='pbr';
const update=()=>{if(!ready||queued)return;queued=true;requestAnimationFrame(()=>{queued=false;renderer.render(scene,cam)})};
controls.addEventListener('change',update);
function size(){
 const w=main.clientWidth,h=main.clientHeight;
 const k=Math.max(1.095,.55*h/w);
 cam.left=-(cam.right=k*.5*w/h);cam.bottom=-(cam.top=k/2);cam.updateProjectionMatrix();renderer.setSize(w,h,false);update()
}
window.addEventListener('resize',size);size();
const angles=__SHOTS__;
let center=new THREE.Vector3(0,.49,0),height=.98;
function choose(i){
 const [title,a,b,zoom,px,py,pz]=angles[i],r=a*Math.PI/180,p=b*Math.PI/180;
 const target=new THREE.Vector3(px,pz,-py).multiplyScalar(height).add(center);
 controls.target.copy(target);cam.position.set(Math.cos(r)*Math.cos(p),Math.sin(p),-Math.sin(r)*Math.cos(p)).multiplyScalar(2*height).add(target);
 cam.zoom=zoom/height;cam.updateProjectionMatrix();controls.update();update();
 for(const [k,btn] of [...$('views').children].entries())btn.setAttribute('aria-pressed',k===i)
}
for(const [i,[title]] of angles.entries()){
 const b=document.createElement('button');b.textContent=title;b.onclick=()=>choose(i);$('views').append(b)
}
controls.addEventListener('start',()=>{for(const b of $('views').children)b.removeAttribute('aria-pressed')});
function material(m){
 mode=m
 for(const item of meshes)item.mesh.material=item[m];
 for(const e of $('modes').children)e.setAttribute('aria-pressed',e.dataset.mode===m);
 update()
}
for(const b of $('modes').children)b.onclick=()=>material(b.dataset.mode);
window.onkeydown=e=>{if(e.metaKey||e.ctrlKey||e.altKey)return;if(/^[1-8]$/.test(e.key))choose(+e.key-1);if(e.key==='0')choose(0);if(e.key.toLowerCase()==='w')material(mode==='white'?'pbr':'white')};
function fail(err){console.error(err);status.textContent='载入失败，请用 Chrome 打开此页，或查看 review 目录内的实渲。'}
async function load(){
 await MeshoptDecoder.ready;
 const b64=$('asset').textContent.trim();const data=new Uint8Array(__SIZE__);
 for(let at=0,block=262144;at<b64.length;at+=block){
   const raw=atob(b64.slice(at,at+block));for(let i=0;i<raw.length;i++)data[at/4*3+i]=raw.charCodeAt(i)
 }
 if(new DataView(data.buffer).getUint32(8,true)!==data.byteLength)throw Error('Length mismatch')
 $('asset').remove();
 if(window.crypto.subtle){
  const hash=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',data))).map(x=>x.toString(16).padStart(2,'0')).join('');
  if(hash!=='__SHA__')throw Error('Checksum mismatch')
 }
 const gl=await new GLTFLoader().setMeshoptDecoder(MeshoptDecoder).parseAsync(data.buffer,'');
 model=gl.scene;let tri=0;
 model.traverse(mesh=>{
 if(!mesh.isMesh)return;
 tri+=(mesh.geometry.index?.count||mesh.geometry.attributes.position.count)/3;
 const pbr=mesh.material;
 meshes.push({mesh,pbr,white:new THREE.MeshStandardMaterial({color:0xbcc4ce,roughness:.8,side:pbr.side}),base:new THREE.MeshBasicMaterial({map:pbr.map,side:pbr.side})})});
 if(tri!==__TRI__)throw Error('Unexpected mesh');
 scene.add(model);model.updateMatrixWorld(true);
 const bounds=new THREE.Box3().setFromObject(model,true);bounds.getCenter(center);height=bounds.max.y-bounds.min.y;
 ready=true;choose(0);material('pbr');renderer.render(scene,cam);
 status.hidden=true;$('info').textContent=tri.toLocaleString('en-US')+' 三角面  ·  '+meshes[0].pbr.map.image.width+' px  ·  原始 GLB';
}
choose(0);load().catch(fail);

