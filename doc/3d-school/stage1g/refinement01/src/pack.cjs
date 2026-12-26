'use strict';
// node pack.cjs R1.glb 修改文件目录 R2.glb /绝对路径/node_modules/meshoptimizer
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const assert = require('node:assert/strict');
const hash = bytes => crypto.createHash('sha256').update(bytes).digest('hex');
const align = n => Math.ceil(n / 4) * 4;
const sourceHash = 'af316743785c972338cf158d05059f3b1a07ea72ab6185516bb685cf55a65a92';
const compression = view => view.extensions?.EXT_meshopt_compression;
const storage = view => compression(view) || view;

function parse(bytes) {
  assert.equal(bytes.readUInt32LE(0), 0x46546c67, 'GLB 标记错误');
  assert.equal(bytes.readUInt32LE(4), 2);
  assert.equal(bytes.readUInt32LE(8), bytes.length);
  assert.equal(bytes.readUInt32LE(16), 0x4e4f534a);
  const end = 20 + bytes.readUInt32LE(12);
  const json = JSON.parse(bytes.toString('utf8', 20, end));
  assert.equal(bytes.readUInt32LE(end + 4), 0x004e4942);
  const bin = bytes.subarray(end + 8);
  assert.equal(bytes.readUInt32LE(end), bin.length);
  assert.equal(align(json.buffers[0].byteLength), bin.length);
  const blocks = json.bufferViews.map(view => {
    const s = storage(view);
    const pos = s.byteOffset || 0;
    assert.equal(s.buffer, 0);
    assert.equal(pos % 4, 0);
    assert.ok(pos + s.byteLength <= json.buffers[0].byteLength);
    return bin.subarray(pos, pos + s.byteLength);
  });
  return {json, blocks};
}

function compose(json, blocks) {
  let size = 0;
  blocks.forEach((block, i) => {
    const s = storage(json.bufferViews[i]);
    s.byteOffset = size;
    s.byteLength = block.length;
    size += align(block.length);
  });
  json.buffers[0].byteLength = size;
  const text = Buffer.from(JSON.stringify(json));
  const end = 20 + align(text.length);
  const out = Buffer.alloc(end + 8 + size);
  out.writeUInt32LE(0x46546c67, 0);
  out.writeUInt32LE(2, 4);
  out.writeUInt32LE(out.length, 8);
  out.writeUInt32LE(end - 20, 12);
  out.writeUInt32LE(0x4e4f534a, 16);
  text.copy(out, 20);
  out.fill(0x20, 20 + text.length, end);
  out.writeUInt32LE(size, end);
  out.writeUInt32LE(0x004e4942, end + 4);
  blocks.forEach((block, i) => out.set(block, end + 8 + storage(json.bufferViews[i]).byteOffset));
  return out;
}

async function main() {
  const [input, folder, output, meshopt] = process.argv.slice(2);
  if (!meshopt || !path.isAbsolute(meshopt)) {
    throw Error('用法　node pack.cjs R1.glb 修改文件目录 R2.glb /绝对路径/node_modules/meshoptimizer');
  }
  const bytes = fs.readFileSync(input);
  assert.equal(hash(bytes), sourceHash, '原件 SHA-256 不匹配');
  if (fs.existsSync(output)) throw Error('拒绝覆盖已有文件 ' + output);
  const original = parse(bytes);
  const json = structuredClone(original.json);
  const blocks = [...original.blocks];
  const targets = ['color.png', 'positions.bin', 'normals.bin'].map(name =>
    fs.readFileSync(path.join(folder, name)));
  const png = targets[0];
  assert.equal(png.toString('hex', 0, 8), '89504e470d0a1a0a', 'PNG 签名错误');
  assert.equal(png.toString('ascii', 12, 16), 'IHDR');
  assert.equal(png.readUInt32BE(16), 4096);
  assert.equal(png.readUInt32BE(20), 4096);
  assert.equal(png[25], 2, '贴图须为 RGB PNG');
  for (const i of [1, 2]) {
    assert.equal(targets[i].length, json.bufferViews[i].byteLength, 'view ' + i + ' 原始字节数不符');
  }
  const {MeshoptEncoder, MeshoptDecoder} = require(meshopt);
  await Promise.all([MeshoptEncoder.ready, MeshoptDecoder.ready]);
  blocks[0] = png;
  Object.assign(json.images[0], {name:'Megumin_04_Head_R2_basecolor', mimeType:'image/png'});
  for (const i of [1, 2]) {
    const e = compression(json.bufferViews[i]);
    delete e.filter; // Already decoded float3 / padded signed bytes. No quantization.
    blocks[i] = MeshoptEncoder.encodeGltfBuffer(targets[i], e.count, e.byteStride, e.mode);
  }

  function decoded(model, i) {
    const v = model.json.bufferViews[i];
    const e = compression(v);
    if (!e) return model.blocks[i];
    const result = Buffer.alloc(v.byteLength);
    MeshoptDecoder.decodeGltfBuffer(result, e.count, e.byteStride, model.blocks[i], e.mode, e.filter || 'NONE');
    return result;
  }

  fs.writeFileSync(output, compose(json, blocks), {flag:'wx'});
  const written = fs.readFileSync(output);
  const candidate = parse(written);
  assert.deepEqual(candidate.json, json);
  assert.deepEqual(candidate.json.asset, original.json.asset);
  assert.deepEqual(candidate.json.accessors, original.json.accessors);
  for (const i of [0, 1, 2, 3, 4]) {
    if (i >= 3) assert.ok(candidate.blocks[i].equals(original.blocks[i]), '原压缩块已改变 ' + i);
    const expected = targets[i] || decoded(original, i);
    const actual = decoded(candidate, i);
    assert.ok(actual.equals(expected), 'view ' + i + ' 解码结果不一致');
    console.log('view', i, 'OK', actual.length, 'bytes');
  }
  console.log('GLB', written.length, 'bytes', 'SHA-256', hash(written));
}
main().catch(error => { console.error(error.message); process.exitCode = 1; });
