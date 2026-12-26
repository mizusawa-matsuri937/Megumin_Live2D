// Stream only the single-mesh GLB pair used for this review.
// The caller passes an external install of meshoptimizer, never a project dependency.
import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { once } from 'node:events'
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { pathToFileURL } from 'node:url'

const { MeshoptDecoder } = await import(
  pathToFileURL(resolve(process.env.MESHOPTIMIZER_DIR, 'meshopt_decoder.mjs'))
)
const [path, sha] = process.argv.slice(2)
const file = readFileSync(path)
assert.equal(createHash('sha256').update(file).digest('hex'), sha)
assert.equal(file.toString('ascii', 0, 4), 'glTF')
const n = file.readUInt32LE(12)
const gltf = JSON.parse(file.subarray(20, 20 + n))
const bin = file.subarray(28 + n)
assert.equal(gltf.nodes.length, 1)
assert.equal(gltf.meshes.length, 1)
assert.equal(gltf.meshes[0].primitives.length, 1)
const mesh = gltf.meshes[0].primitives[0]
const material = gltf.materials[mesh.material]
const texture = gltf.textures[material.pbrMetallicRoughness.baseColorTexture.index]
const image = gltf.images[texture.source]

await MeshoptDecoder.ready
function view(id) {
  const v = gltf.bufferViews[id]
  const ext = v.extensions?.EXT_meshopt_compression
  if (!ext) {
    assert.equal(v.buffer, 0)
    const offset = v.byteOffset ?? 0
    return bin.subarray(offset, offset + v.byteLength)
  }
  const { count, byteStride, byteOffset = 0, byteLength, mode, filter } = ext
  const dst = new Uint8Array(v.byteLength)
  const src = bin.subarray(byteOffset, byteOffset + byteLength)
  MeshoptDecoder.decodeGltfBuffer(dst, count, byteStride, src, mode, filter)
  return dst
}

function data(id, componentType, stride) {
  const acc = gltf.accessors[id]
  const bytes = view(acc.bufferView)
  assert.equal(acc.byteOffset ?? 0, 0)
  assert.equal(acc.componentType, componentType)
  assert.equal(bytes.length, acc.count * stride)
  return bytes
}

// All coordinates are in mesh-local space. Position / normal / UV / index
// records are packed little-endian float3 / padded snorm8x3 / float2 / uint32.
const base = view(image.bufferView)
const position = data(mesh.attributes.POSITION, 5126, 12)
const normal = data(mesh.attributes.NORMAL, 5120, 4)
const uv = data(mesh.attributes.TEXCOORD_0, 5126, 8)
const index = data(mesh.indices, 5125, 4)
const header = new Uint32Array([base.length, position.length / 12, index.length / 12])
for (const block of [new Uint8Array(header.buffer), base, position, normal, uv, index]) {
  if (!process.stdout.write(block)) await once(process.stdout, 'drain')
}
