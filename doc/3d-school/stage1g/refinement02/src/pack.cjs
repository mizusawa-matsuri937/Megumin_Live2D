'use strict';
// Only the first, embedded image is replaced. Copy all following bytes verbatim.
const fs = require('node:fs');
const assert = require('node:assert/strict');
const sha = b=>require('node:crypto').createHash('sha256').update(b).digest('hex');
const [source,texture,output] = process.argv.slice(2);
const input=fs.readFileSync(source);
assert.equal(sha(input),'81b9022dd3fab2ce76a9836c4aadb9efd9f21e6e7d0aa83a00fc983a845b64fa');
const align=n=>(n+3)&~3;
function parse(b){
  assert.equal(b.toString('ascii',0,4),'glTF');
  assert.equal(b.readUInt32LE(4),2);
  assert.equal(b.readUInt32LE(8),b.length);
  assert.equal(b.readUInt32LE(16),0x4e4f534a);
  const end=20+b.readUInt32LE(12);
  const g=JSON.parse(b.subarray(20,end)),bin=b.subarray(end+8);
  assert.equal(b.readUInt32LE(end+4),0x004e4942);
  assert.equal(bin.length,b.readUInt32LE(end));
  assert.equal(g.buffers[0].byteLength,bin.length);
  return {g,bin};
}
const {g,bin}=parse(input), picture=fs.readFileSync(texture);
assert.equal(picture.subarray(0,8).toString('hex'),'89504e470d0a1a0a');
assert.equal(picture.readUInt32BE(16),4096);
assert.equal(picture.readUInt32BE(20),4096);
assert.equal(picture[25],2);
const meta=structuredClone(g),img=meta.bufferViews[0];
assert.equal(meta.images[0].mimeType,'image/png');
assert.equal(meta.images[0].bufferView,0); assert.equal(img.byteOffset,0);
assert.equal(img.buffer,0);
const oldSize=align(img.byteLength),newSize=align(picture.length),diff=newSize-oldSize;
const chunk=v=>v.extensions.EXT_meshopt_compression;
img.byteLength=picture.length;
meta.images[0].name='Megumin_04_Head_R3_basecolor';
meta.buffers[0].byteLength+=diff;
for(const v of meta.bufferViews.slice(1)){
  const s=chunk(v);
  assert.equal(s.buffer,0);assert.ok(s.byteOffset>=oldSize);
  s.byteOffset+=diff;
}
const js=Buffer.from(JSON.stringify(meta)),J=align(js.length),B=bin.length+diff;
const out=Buffer.alloc(28+J+B);
input.copy(out,0,0,20);out.writeUInt32LE(out.length,8);out.writeUInt32LE(J,12);
js.copy(out,20);out.fill(0x20,20+js.length,20+J);
out.writeUInt32LE(B,20+J);out.writeUInt32LE(0x004e4942,24+J);
picture.copy(out,28+J);bin.copy(out,28+J+newSize,oldSize);
fs.writeFileSync(output,out,{flag:'wx'});
const readback=fs.readFileSync(output),test=parse(readback);
assert.deepEqual(test.g,meta);
assert.ok(test.bin.subarray(0,picture.length).equals(picture));
assert.ok(test.bin.subarray(newSize).equals(bin.subarray(oldSize)));
const restored=structuredClone(test.g);
restored.bufferViews[0].byteLength=g.bufferViews[0].byteLength;
restored.images[0].name=g.images[0].name;
restored.buffers[0].byteLength-=diff;
const attrs=['POSITION','NORMAL','TEXCOORD_0','INDEX'];
restored.bufferViews.slice(1).forEach((v,i)=>{
  const e=chunk(v),now=e.byteOffset;
  assert.ok(now%4===0&&now+e.byteLength<=B);
  e.byteOffset-=diff;
  const old=bin.subarray(e.byteOffset,e.byteOffset+e.byteLength);
  assert.ok(old.equals(test.bin.subarray(now,now+e.byteLength)));
  console.log(attrs[i],'identical',e.count,sha(old));
});
assert.deepEqual(restored,g);
console.log('R2',input.length,sha(input));
console.log('R3',readback.length,sha(readback));
