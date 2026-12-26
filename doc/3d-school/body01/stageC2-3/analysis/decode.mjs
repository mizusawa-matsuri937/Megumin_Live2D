// C2-3 read-only decode. Supports C01 regression entirely in memory with --check-c01.
// Uses only the SHA-256 pinned local decoder module from Three.js r172. No dependency installs.
import fs from 'node:fs'
import path from 'node:path'
import {fileURLToPath} from 'node:url'
import crypto from 'node:crypto'
import {execFileSync} from 'node:child_process'
import assert from 'node:assert/strict'
const D=path.dirname(fileURLToPath(import.meta.url))
const check=process.argv.includes('--check-c01')
const root=path.resolve(D,check?'../../stageC':'..')
const name=check?'Megumin_School_Body_C01.glb':'H02_Right_Hand.glb'
const hash=a=>crypto.createHash('sha256').update(a).digest('hex')
const decoderHash='01f48524f4bac6141eaba07e94cc36e7ee56f311796fa6117c159842941b0468'
async function decoder(){
  const modulePath='/private/tmp/body01-c01-lib/node_modules/three/examples/jsm/libs/meshopt_decoder.module.js'
  let b
  if(fs.existsSync(modulePath))b=fs.readFileSync(modulePath)
  else b=execFileSync('python3',['-B','-c',[
    'import hashlib,tarfile,sys',
    'from pathlib import Path',
    'sha="e87320325cd4f7b32c57b0ffb58f156b7f1bf37933f18257f8179f2a3b2930d02fd15c7a7713288073ab9d197fb1b308b3704f50a8a33ea0ea27ff94c096c8a3"',
    'p=Path.home()/".npm/_cacache/content-v2/sha512"/sha[:2]/sha[2:4]/sha[4:]',
    'with p.open("rb") as f:assert hashlib.file_digest(f,"sha512").hexdigest()==sha',
    'with tarfile.open(p,"r:gz") as t:sys.stdout.buffer.write(t.extractfile("package/examples/jsm/libs/meshopt_decoder.module.js").read())'
  ].join('\n')])
  assert.equal(hash(b),decoderHash)
  const {MeshoptDecoder:d}=await import("data:text/javascript;base64,"+b.toString("base64"))
  await d.ready
  return d
}
function parse(bytes){
  assert.equal(bytes.toString('ascii',0,4),'glTF')
  assert.equal(bytes.readUInt32LE(4),2)
  assert.equal(bytes.readUInt32LE(8),bytes.length)
  assert.equal(bytes.readUInt32LE(16),0x4e4f534a)
  const end=20+bytes.readUInt32LE(12)
  assert.equal(bytes.readUInt32LE(end+4),0x004e4942)
  assert.equal(end+8+bytes.readUInt32LE(end),bytes.length)
  return [JSON.parse(bytes.subarray(20,end)),bytes.subarray(end+8)]
}
const raw=fs.readFileSync(path.join(root,'raw',name))
const record=JSON.parse(fs.readFileSync(path.join(root,'records','original_glb.json')))
const rawHash=hash(raw)
assert.equal(rawHash,record.sha256)
if (record.size!==undefined)assert.equal(raw.length,record.size)
const [g,bin]=parse(raw)
const immutable=JSON.stringify([g.nodes,g.scenes,g.meshes,g.images,g.materials,g.textures])
const compressed='EXT_meshopt_compression',quantized='KHR_mesh_quantization'
const hasCodec=g.bufferViews.some(v=>v.extensions?.[compressed])
const dec=hasCodec?await decoder():null
const roles=new Map()
for(const m of g.meshes) for(const p of m.primitives){
  assert(!p.extensions?.KHR_draco_mesh_compression)
  for(const [attr,k] of Object.entries(p.attributes))roles.set(k,attr)
}
const summary=[],chunks=[],expanded=[]
let offset=0
for(const [i,v] of g.bufferViews.entries()){
  const e=v.extensions?.[compressed],s=e||v
  assert.equal(s.buffer,0)
  const at=s.byteOffset||0
  const buf=bin.subarray(at,at+s.byteLength)
  assert.equal(buf.length,s.byteLength)
  let data=buf
  if(e){
    assert.equal(v.byteLength,e.byteStride*e.count)
    data=Buffer.alloc(v.byteLength)
    dec.decodeGltfBuffer(data,e.count,e.byteStride,buf,e.mode,e.filter)
    delete v.extensions[compressed]
    if(!Object.keys(v.extensions).length)delete v.extensions
  }
  const used=g.accessors.map((a,k)=>({a,k})).filter(({a})=>a.bufferView===i)
  for (const {a,k} of used){
    const attr=roles.get(k)
    if(!attr || !/^(POSITION|NORMAL|TANGENT|TEXCOORD_\d+)$/.test(attr) || a.componentType===5126)continue
    assert.equal(used.length,1,'Unexpected interleaved quantization')
    const n={VEC2:2,VEC3:3,VEC4:4}[a.type]
    const [bytes,read,max]={5120:[1,'readInt8',127],5121:[1,'readUInt8',255],5122:[2,'readInt16LE',32767],5123:[2,'readUInt16LE',65535]}[a.componentType]
    const stride=v.byteStride||e?.byteStride||bytes*n
    const x=new Float32Array(n*a.count)
    const convert=value=>a.normalized?Math.max(-1,value/max):value
    for(let j=0;j<a.count;j++)for(let l=0;l<n;l++)x[n*j+l]=convert(data[read]((a.byteOffset||0)+stride*j+bytes*l))
    expanded.push({accessor:k,semantic:attr,from:a.componentType,normalized:!!a.normalized,to:5126})
    for(const prop of ['min','max'])if(a[prop])a[prop]=a[prop].map(convert)
    delete a.normalized
    if(a.byteOffset)a.byteOffset=0
    a.componentType=5126
    v.byteStride=n*4
    data=Buffer.from(x.buffer)
  }
  v.buffer=0;v.byteOffset=offset;v.byteLength=data.byteLength
  const pad=Buffer.alloc((-data.byteLength)&3)
  chunks.push(data,pad)
  offset+=data.byteLength+pad.length
  summary.push({view:i,bytes:data.length,sha256:hash(data),codec:e?.mode||null})
}
for (const prop of ['extensionsUsed','extensionsRequired']){
  if(g[prop])g[prop]=g[prop].filter(x=>![compressed,quantized].includes(x))
  if(!g[prop]?.length)delete g[prop]
}
g.buffers=[{byteLength:offset}]
assert.equal(immutable,JSON.stringify([g.nodes,g.scenes,g.meshes,g.images,g.materials,g.textures]))
const text=JSON.stringify(g)
const js=Buffer.from(text+' '.repeat((-Buffer.byteLength(text))&3))
const u=x=>{const b=Buffer.alloc(4);b.writeUInt32LE(x);return b}
const file=Buffer.concat([Buffer.from("glTF"),u(2),u(28+js.length+offset),u(js.length),Buffer.from("JSON"),js,u(offset),u(0x004e4942),...chunks])
const [doc,table]=parse(file)
for(const [k,v] of doc.bufferViews.entries())assert.equal(hash(table.subarray(v.byteOffset,v.byteOffset+v.byteLength)),summary[k].sha256)
for(const im of doc.images||[]){
  const q=doc.bufferViews[im.bufferView]
  assert(q && summary[im.bufferView].codec===null)
}
let triangles=0
for(const m of doc.meshes)for(const p of m.primitives){
  assert.equal(p.mode??4,4)
  const a=doc.accessors[p.indices],v=doc.bufferViews[a.bufferView],count=doc.accessors[p.attributes.POSITION].count
  const [bytes,read]={5121:[1,'readUInt8'],5123:[2,'readUInt16LE'],5125:[4,'readUInt32LE']}[a.componentType]
  let max=0
  for(let j=0;j<a.count;j++)max=Math.max(max,table[read](v.byteOffset+(a.byteOffset||0)+j*(v.byteStride||bytes)))
  assert.equal(a.count%3,0)
  assert(max<count)
  triangles+=a.count/3
}
const sha=hash(file)
if(check){
  assert.equal(sha,"6c7467e69b9d4dfa1a3d3dd5a92c3c8d57d93d5d6894d2f7e169d38884bd864b")
  console.log('In-memory C01 regression OK. No files written.',sha)
}else{
  const out=path.join(root,'compatible','H02_blender.glb')
  if(!fs.existsSync(out))fs.writeFileSync(out,file,{flag:'wx'})
  assert.equal(hash(fs.readFileSync(out)),sha)
  assert.equal(hash(fs.readFileSync(path.join(root,'raw',name))),rawHash)
  const log={file:path.basename(out),sha256:sha,size:file.byteLength,original_sha256:rawHash,decoder_sha256:hasCodec?decoderHash:null,triangles,expanded,views:summary}
  fs.writeFileSync(path.join(D,'decoded.json'),JSON.stringify(log,null,2)+'\n')
  console.log('H02 verified',sha,triangles,'triangles')
}

