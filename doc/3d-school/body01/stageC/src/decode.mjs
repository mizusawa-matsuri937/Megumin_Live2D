// Decode EXT_meshopt_compression on a separate copy. Preserve all indices, UVs, transforms and original JPEG bytes.
import fs from 'node:fs'
import crypto from 'node:crypto'
import path from 'node:path'
import {fileURLToPath,pathToFileURL} from 'node:url'
import assert from 'node:assert/strict'
const {MeshoptDecoder: dec}=await import(pathToFileURL(path.resolve(process.argv[2])).href)
await dec.ready
const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'..')
const src=fs.readFileSync(root+'/raw/Megumin_School_Body_C01.glb')
const sha=b=>crypto.createHash('sha256').update(b).digest('hex')
assert.equal(sha(src),JSON.parse(fs.readFileSync(root+'/records/original_glb.json')).sha256)
const jsonLen=src.readUInt32LE(12)
const gl=JSON.parse(src.subarray(20,20+jsonLen))
const bin=src.subarray(28+jsonLen)
let parts=[],offset=0,summary=[]
for (let i=0;i<gl.bufferViews.length;i++){
 const v=gl.bufferViews[i]
 const e=v.extensions?.EXT_meshopt_compression
 let output
 if(e){
   output=Buffer.alloc(v.byteLength)
   assert.equal(output.length,e.count*e.byteStride)
   dec.decodeGltfBuffer(output,e.count,e.byteStride,bin.subarray(e.byteOffset,e.byteOffset+e.byteLength),e.mode,e.filter)
   const a=gl.accessors.find(x=>x.bufferView===i)
   if(a.componentType===5120){
     assert.equal(a.normalized,true);assert.equal(a.type,'VEC3')
     const normal=new Float32Array(a.count*3)
     for(let j=0;j<a.count;j++)for(let k=0;k<3;k++)normal[j*3+k]=Math.max(-1,output.readInt8(j*e.byteStride+k)/127)
     output=Buffer.from(normal.buffer)
     delete a.normalized;a.componentType=5126;v.byteStride=12
   }else if(a.componentType===5125){
     let max=0
     for(let j=0;j<a.count;j++)max=Math.max(max,output.readUInt32LE(4*j))
     assert(max<gl.accessors[0].count)
   }
   delete v.extensions
 }else output=bin.subarray(v.byteOffset,v.byteOffset+v.byteLength)
 v.buffer=0;v.byteOffset=offset;v.byteLength=output.length
 const pad=Buffer.alloc((-output.length)&3)
 parts.push(output,pad);offset+=output.length+pad.length
 summary.push({view:i,bytes:v.byteLength,sha256:sha(output)})
}
delete gl.extensionsUsed;delete gl.extensionsRequired;gl.buffers=[{byteLength:offset}]
const st=JSON.stringify(gl),js=Buffer.from(st+' '.repeat((-Buffer.byteLength(st))&3))
const u32=i=>{const b=Buffer.alloc(4);b.writeUInt32LE(i);return b}
const file=Buffer.concat([Buffer.from('glTF'),u32(2),u32(28+js.length+offset),u32(js.length),Buffer.from('JSON'),js,u32(offset),Buffer.from('BIN\x00'),...parts])
fs.mkdirSync(root+'/compatible',{recursive:true})
const out=root+'/compatible/C01_blender.glb'
if(fs.existsSync(out))assert.equal(sha(file),sha(fs.readFileSync(out)))
else fs.writeFileSync(out,file,{flag:'wx'})
fs.writeFileSync(root+'/records/decoded.json',JSON.stringify({file:path.basename(out),size:file.length,sha256:sha(file),buffers:summary},null,2))
console.log('Uncompressed',file.length,sha(file))

