'use strict';
// node build.cjs original.glb revised.glb preview.html /path/to/node_modules/meshoptimizer
const fs = require('node:fs');
const path = require('node:path');
const {createHash} = require('node:crypto');
const [original, revised, destination, meshopt] = process.argv.slice(2);
if (!meshopt || !/\.html?$/i.test(destination)) {
  throw Error('用法　node build.cjs 原件.glb 候选.glb 目标.html meshoptimizer目录');
}

// Store matching views only once, even when the enclosing GLBs use different offsets.
const entries = [], chunks = [], ids = new Map();
function register(bin, view) {
  const extension = view.extensions?.EXT_meshopt_compression;
  const source = extension || view;
  const start = source.byteOffset || 0;
  const end = start + source.byteLength;
  if (source.buffer !== 0 || start < 0 || end > bin.length) throw Error('bufferView 未内嵌或越界');
  const data = bin.subarray(start, end);
  const info = {bytes: view.byteLength};
  if (extension) {
    const {count, byteStride, mode, filter = 'NONE'} = extension;
    if (count * byteStride !== view.byteLength) throw Error('meshopt 输出长度不符');
    info.decode = [count, byteStride, mode, filter];
  }
  const key = createHash('sha256').update(data).update(JSON.stringify(info)).digest('hex');
  if (!ids.has(key)) {
    ids.set(key, entries.length);
    entries.push(info);
    chunks.push(data);
  }
  return ids.get(key);
}

function readModel(filename) {
  const file = fs.readFileSync(filename);
  if (file.toString('ascii', 0, 4) !== 'glTF' || file.readUInt32LE(4) !== 2 ||
      file.readUInt32LE(8) !== file.length) throw Error('不是有效的 GLB 2.0 文件');
  let gltf, bin;
  for (let start = 12; start < file.length;) {
    const end = start + 8 + file.readUInt32LE(start);
    if (end > file.length) throw Error('GLB 数据块长度错误');
    const kind = file.readUInt32LE(start + 4);
    if (kind === 0x4e4f534a) gltf = JSON.parse(file.toString('utf8', start + 8, end));
    if (kind === 0x004e4942) bin = file.subarray(start + 8, end);
    start = end;
  }
  if (!gltf || !bin) throw Error('缺少内嵌 JSON 或 BIN 数据块');
  const node = gltf.nodes.find(n => n.mesh != null);
  const mesh = gltf.meshes[node.mesh];
  const prim = mesh.primitives[0];
  if (mesh.primitives.length !== 1 || (prim.mode ?? 4) !== 4 || prim.indices == null) {
    throw Error('此查看器需要单个带索引的三角面网格');
  }
  const packed = new Map();
  function viewID(i) {
    if (!packed.has(i)) packed.set(i, register(bin, gltf.bufferViews[i]));
    return packed.get(i);
  }
  function accessor(i) {
    const a = gltf.accessors[i];
    const v = gltf.bufferViews[a.bufferView];
    if (a.sparse || !v) throw Error('需要连续存储的顶点与索引');
    const components = {SCALAR:1, VEC2:2, VEC3:3, VEC4:4}[a.type];
    const stride = v.byteStride || 0;
    return {id:viewID(a.bufferView), count:a.count, offset:a.byteOffset || 0,
      stride, components, type:a.componentType, normalized:!!a.normalized};
  }
  const texture = gltf.materials[prim.material].pbrMetallicRoughness.baseColorTexture.index;
  const image = gltf.images[gltf.textures[texture].source];
  if (!['image/jpeg','image/png'].includes(image.mimeType) || image.bufferView == null) {
    throw Error('需要内嵌 PNG 或 JPEG 底色贴图');
  }
  const attributes = ['POSITION','NORMAL','TEXCOORD_0'].map(k => accessor(prim.attributes[k]));
  return {attributes, indices:accessor(prim.indices), image:viewID(image.bufferView),
    mime:image.mimeType, translation:node.translation || [0,0,0]};
}

const models = [readModel(original), readModel(revised)];
// Embed only the agreed images. Each reference is shown at its original aspect ratio.
const here = path.resolve(__dirname,'../../..');
const pack = path.resolve(here,'../head-reference-pack');
const sources = [
  path.resolve(here,'../../../Megumin_3D_Reference/00_live2d_originals/live2d_face_hat_closeup.png'),
  path.resolve(here,'refined/04/front.png'),
  path.resolve(pack,'03_profile_and_34_closeup_anatomy.jpg'),
  path.resolve(pack,'05_3d_figure_style_turntable_hatless.jpg'),
  path.resolve(pack,'04_pitch_and_rear_angles_grid.jpg'),
  path.resolve(pack,'06_verified_canon_hatted_refs.png'),
  path.resolve(here,'round1/inputs/back.png')
].map(file => 'data:image/' + (file.endsWith('.png') ? 'png' : 'jpeg') +
  ';base64,' + fs.readFileSync(file).toString('base64'));
const template = fs.readFileSync(path.join(__dirname, 'template.html'), 'utf8');
const library = file => fs.readFileSync(path.join(meshopt, file), 'utf8');
const decoder = '/*\n' + library('LICENSE.md') + '\n*/\n' + library('meshopt_decoder.js');
if (/<\/script/i.test(decoder)) throw Error('解码器包含脚本结束标记');
const data = JSON.stringify({models, entries}).replaceAll('<', '\\u003c');
const html = template.replace('/*__DECODER__*/', () => decoder)
  .replace('/*__MANIFEST__*/', () => data)
  .replace('/*__REFERENCES__*/', () => JSON.stringify(sources));
const [head, tail] = html.split('<!--__BUFFERS__-->');
if (!tail || html === template) throw Error('页面模板标记缺失');
for (const section of html.matchAll(/<script>([\s\S]*?)<\/script>/g)) new Function(section[1]);
fs.mkdirSync(path.dirname(destination), {recursive:true});
const fd = fs.openSync(destination, 'wx');
try {
  fs.writeFileSync(fd, head);
  chunks.forEach((chunk, id) => {
    fs.writeFileSync(fd, '<script type="application/octet-stream" id="bin' + id + '">');
    fs.writeFileSync(fd, chunk.toString('base64'));
    fs.writeFileSync(fd, '</script>\n');
  });
  fs.writeFileSync(fd, tail);
} finally {
  fs.closeSync(fd);
}
console.log('离线对比页', destination, fs.statSync(destination).size, 'bytes',
  entries.length, '个独立数据块', models.map(m => m.indices.count / 3).join(' / '), '三角面');
