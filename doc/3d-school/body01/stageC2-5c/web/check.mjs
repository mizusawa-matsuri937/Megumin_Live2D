import fs from 'node:fs';
import assert from 'node:assert/strict';
import * as T from 'three';
import {prepare, C, all, loadLayer, renderReview} from './viewer.mjs';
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
const named=id=>all.find(i=>i.id===id);
const faces=items=>items.reduce((s,i)=>s+i.mesh.geometry.index.count/3,0);
assert.equal(faces(all),C.triangles.C25B);
assert.equal(faces(all),C.triangles.C25C);
for(const i of all){
 const g=i.mesh.geometry;
 assert.ok(g.boundingSphere&&Number.isFinite(g.boundingSphere.radius));
 assert.ok(g.index.count>0&&g.index.count%3===0&&g.attributes.normal.count===g.attributes.position.count);
 if(Array.isArray(i.mat))assert.equal(g.groups.reduce((s,v)=>s+v.count,0),g.index.count);
 if(!i.id.endsWith('Tint'))assert.equal(i.mat,i.renewed);
}
const old=new Float32Array(C.change.corners),now=new Float32Array(old.length);
let cursor=0;
const digest=async a=>Buffer.from(await crypto.subtle.digest('SHA-256',a)).toString('hex');
for(const [key,parent,base] of [['hostTint','bodyB',C.host.kept],['patchTint','waistPatch',C.meshes.waistPatch.faces]]){
 const t=named(key);
 if(!C.change.counts[key])continue;
 assert.equal(faces([named(parent),t]),base);
 assert.equal(faces([t]),C.change.counts[key]);
 const data=t.mesh.geometry.attributes.dyeInputs;
 for(let i=0;i<data.count;i++){
  old[cursor]=data.getX(i);now[cursor++]=data.getY(i)
 }
 for(const [m,channel] of [[t.mat,'x'],[t.renewed,'y']]){
  const shader={...T.ShaderLib.physical,uniforms:{}};
  m.onBeforeCompile(shader);
  assert.ok(shader.vertexShader.includes('dyeControl=dyeInputs.'+channel));
  assert.ok(shader.fragmentShader.includes('smoothstep(0.31,0.69,dyeControl)'));
  assert.ok(shader.fragmentShader.includes('mix(specularIntensity,innerFinish.z,pleatMix)'));
 }
}
assert.equal(cursor,C.change.corners);
assert.equal(await digest(old),C.change.old_control_sha256);
assert.equal(await digest(now),C.change.new_control_sha256);
assert.equal(faces([named('pleat')]),C.triangles.pleat);
assert.equal(named('pleat').mat,named('pleat').renewed);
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
for(const id of ['stage','versions','home','plus','minus','views','closeups','summary','tag','loading','plates']){
 assert.ok(source.includes('id="'+id+'"'));
 dom[id]=new Element(id)
}
dom.versions.children=['C25B','C25C'].map(x=>new Element(x));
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
const pose=()=>[...camera.matrixWorld.elements,...camera.projectionMatrix.elements];
const views=[...dom.views.children,...dom.closeups.children];
assert.equal(views.length,Object.keys(C.shots).length);
const vector=([x,y,z])=>new T.Vector3(x,z,-y);
assert.ok(camera.position.distanceTo(vector(C.shots.waist.pos))<1e-7);
const paths=all.map(i=>i.mesh.geometry);
for(const b of views){
 b.onclick();
 const c=C.shots[b.dataset.id],target=vector(c.target).project(camera);
 assert.ok(Math.hypot(target.x,target.y)<1e-7 && Math.abs(target.z)<1);
 assert.ok(camera.position.distanceTo(vector(c.pos))<1e-7);
 dom.plus.onclick();
 const stable=pose();
 assert.ok(camera.zoom>1);
 for(const v of dom.versions.children){
  v.onclick();
  assert.deepEqual(pose(),stable);
  for(const [i,item] of all.entries()){
   assert.equal(item.mesh.geometry,paths[i]);
   assert.equal(item.mesh.material,v.dataset.id==='C25C'?item.renewed:item.mat);
   assert.ok(item.mesh.visible);
  }
 }
}
dom.home.onclick();
assert.equal(camera.zoom,1);
console.log(JSON.stringify({runtime:'Node offline mesh checks, Three cameras, mock DOM, no GPU rasterization',meshopt:true,node_decoding_ms:decodeMs,hash_checks:n,objects:all.length,shared_geometry:true,verified_corner_controls:cursor,unchanged_separate_pleat:true,material_shader_source:true,camera_presets:views.length,version_switch_zoom_preserved:true}));

