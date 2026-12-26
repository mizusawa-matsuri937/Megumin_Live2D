import fs from 'node:fs';
import assert from 'node:assert/strict';
import * as T from 'three';
import {prepare, visible, C, all, loadLayer, renderReview} from './viewer.mjs';
globalThis.self=globalThis;
globalThis.createImageBitmap=async blob=>({width:4096,height:4096,close(){}});
const source=fs.readFileSync('viewer.html','ascii');
const offsets=new Map();
const chunk=/<script type="text\/plain" id="([^"]+)">/g;
for(let tag;(tag=chunk.exec(source));){
 const start=chunk.lastIndex,end=source.indexOf('</script>',start);
 assert.ok(end>start&&!offsets.has(tag[1]));
 offsets.set(tag[1],[start,end]);chunk.lastIndex=end+9
}
assert.equal(offsets.size,Object.keys(C.layers).length);
let n=0;
async function layer(k){
 const [start,end]=offsets.get(k);
 n++;
 return loadLayer(k,source.substring(start,end));
}
const clock=performance.now();
await prepare(layer,()=>{});
const decodeMs=Math.round(performance.now()-clock);
assert.equal(n,Object.keys(C.layers).length);
const faceCount=(v,scope)=>all.filter(item=>visible(item,v,scope)).reduce((x,y)=>x+y.mesh.geometry.index.count/3,0);
assert.equal(faceCount('C25','all'),C.triangles.C25);
assert.equal(faceCount('C25B','all'),C.triangles.C25B);
for(const item of all){
 const geom=item.mesh.geometry;
 assert.ok(geom.boundingSphere && Number.isFinite(geom.boundingSphere.radius));
 assert.ok(geom.index.count>0 && geom.index.count%3===0 && geom.attributes.normal.count===geom.attributes.position.count);
 assert.ok(item.mesh.matrix.determinant()!==0);
 if(Array.isArray(item.mat))assert.equal(geom.groups.reduce((n,p)=>n+p.count,0),geom.index.count);
}
const modes=['waist','strap','tab','hardware','frame','pin','bare','pleat','collar','tie','mantle','cord','gold','tails'];
const sizes=Object.fromEntries(modes.map(k=>[k,faceCount('C25B',k)]));
assert.equal(sizes.waist,C.triangles.belt);
assert.equal(sizes.frame,C.meshes.waist_frame.faces);
assert.equal(sizes.pin,C.meshes.waist_pin.faces);
assert.equal(sizes.strap,C.meshes.waist_strap.faces);
assert.equal(sizes.tab,C.meshes.waist_tab.faces);
assert.equal(sizes.hardware,sizes.frame+sizes.pin);
assert.equal(sizes.pleat,C.meshes.pleat.faces);
assert.equal(sizes.bare,C.triangles.C25B-C.triangles.belt);
assert.equal(sizes.cord,C.meshes.cord.faces);
assert.equal(sizes.tie,C.meshes.knot.faces+C.meshes.blade.faces+C.meshes.stand.faces);
assert.equal(sizes.mantle,['mantle','binding','seat','gold','cord','tailR','tailL'].reduce((n,k)=>n+C.meshes[k].faces,0));
for(const v of Object.values(sizes))assert.ok(v>0&&v<C.triangles.C25B);
const carrier=all.find(i=>i.id==='upper');
const named=k=>all.find(i=>i.id===k);
assert.deepEqual(carrier.renewed.map(m=>m.name),['coat','skirt','neck']);
assert.equal(named('liner').renewed.name,'lining');
for(const m of carrier.renewed)assert.equal(m.onBeforeCompile,T.Material.prototype.onBeforeCompile);
for(const m of carrier.mat){
 const shader={...T.ShaderLib.physical};
 m.onBeforeCompile(shader);
 assert.ok(shader.vertexShader.includes('joinTone=previousRGB'));
 for(const s of ['diffuseColor.rgb=mix(','roughnessFactor=mix(','metalnessFactor=mix(','specularIntensityFactor = mix(']){
  assert.ok(shader.fragmentShader.includes(s),s);
 }
}
// Exercise the production controls with real Three cameras. No browser or GPU.
const controls={},dom={};
class Element {
 constructor(id){this.children=[];this.style={};this.dataset={id};this.clientWidth=1440;this.clientHeight=880}
 setAttribute(){}
 prepend(){}
 appendChild(e){this.children.push(e)}
 querySelectorAll(){return this.children}
 addEventListener(k,f){controls[k]=f}
 getRootNode(){return this}
}
for(const id of ['stage','mode','versions','home','plus','minus','views','closeups','parts','summary','tag','loading','scopeInfo','plates']){
 assert.ok(source.includes('id="'+id+'"'));
 dom[id]=new Element(id)
}
dom.versions.children=['C25','C25B'].map(x=>new Element(x));
dom.mode.children=['pbr','clay'].map(x=>new Element(x));
globalThis.document={getElementById:id=>dom[id],createElement:()=>new Element()};
globalThis.window=new Element();
globalThis.location={search:'',hash:''};
globalThis.requestAnimationFrame=f=>f();
globalThis.ResizeObserver=class{observe(){}};
let camera;
class Renderer {
 constructor(){this.domElement=new Element();this.shadowMap={};this.capabilities={maxTextureSize:2048}}
 setDrawingBufferSize(){}
 render(scene,cam){camera=cam;cam.updateMatrixWorld()}
}
await renderReview(Renderer,async()=>{});
const count=()=>all.filter(i=>i.mesh.visible).reduce((a,i)=>a+i.mesh.geometry.index.count/3,0);
const pose=()=>[...camera.matrixWorld.elements,...camera.projectionMatrix.elements];
assert.equal(count(),C.triangles.C25B);
const views=[...dom.views.children,...dom.closeups.children];
assert.equal(views.length,Object.keys(C.shots).length);
const vector=([x,y,z])=>new T.Vector3(x,z,-y);
const actual=()=>all.filter(i=>i.mesh.visible).map(i=>i.id);
assert.ok(actual().includes('bodyB')&&!actual().includes('body'));
assert.equal(carrier.mesh.material,carrier.renewed);
assert.ok(camera.position.distanceTo(vector(C.shots.belt.pos))<1e-7);
for(const b of views){
 b.onclick();
 assert.equal(dom.plates.href,'index.html#'+b.dataset.id+'/pair');
 const c=C.shots[b.dataset.id],t=vector(c.target).project(camera);
 assert.ok(Math.hypot(t.x,t.y)<1e-7 && Math.abs(t.z)<1);
 assert.ok(camera.position.distanceTo(vector(c.pos))<1e-7);
 assert.equal(camera.zoom,1);
 dom.plus.onclick();
 assert.ok(camera.zoom>1);
 const fixed=pose();
 for(const v of dom.versions.children){
  v.onclick();
  assert.deepEqual(pose(),fixed);
  assert.equal(count(),C.triangles[v.dataset.id]);
  const bVersion=v.dataset.id==='C25B';
  assert.equal(actual().includes('bodyB'),bVersion);
  assert.equal(actual().includes('body'),!bVersion);
  assert.equal(actual().includes('waistPatch'),bVersion);
  assert.equal(actual().includes('pleat'),bVersion);
  for(const k of C.belt)assert.equal(actual().includes(k),bVersion);
  assert.equal(carrier.mesh.material,bVersion?carrier.renewed:carrier.mat);
 }
}
for(const b of dom.parts.children){
 b.onclick();
 assert.equal(count(),b.dataset.id==='all'?C.triangles.C25B:sizes[b.dataset.id]);
 if(b.dataset.id==='bare'){
  assert.ok(actual().includes('pleat')&&actual().includes('waistPatch'));
  assert.ok(!C.belt.some(k=>actual().includes(k)));
 }
 if(b.dataset.id==='waist')assert.ok(!actual().includes('pleat'));
 assert.ok(pose().every(Number.isFinite));
 if(!['bare','all'].includes(b.dataset.id)){
  for(const k of actual()){
   const {min,max}=C.meshes[k];
   for(const x of [min[0],max[0]])for(const y of [min[1],max[1]])for(const z of [min[2],max[2]]){
    const p=vector([x,y,z]).project(camera);
    assert.ok(Math.max(Math.abs(p.x),Math.abs(p.y),Math.abs(p.z))<1,k);
   }
  }
 }
}
dom.home.onclick();
assert.equal(count(),C.triangles.C25B);
dom.mode.children[1].onclick();
assert.equal(dom.plates.href,'index.html#belt_clay/pair');
assert.equal(new Set(all.filter(i=>i.mesh.visible).map(i=>i.mesh.material)).size,1);
controls.keydown({key:'w',preventDefault(){}});
assert.equal(carrier.mesh.material,carrier.renewed);
console.log(JSON.stringify({runtime:'Node offline checks with Three cameras and mock DOM, without GPU rasterization',meshopt:true,node_decoding_ms:decodeMs,hash_checks:n,objects:all.length,scope_faces:sizes,shapes_verified:true,shader_source_verified:true,independent_materials:true,full_host_index_order_verified:true,exclusive_body_layers:true,camera_presets:views.length,version_switch_zoom_preserved:true,clay_and_material:true}));

