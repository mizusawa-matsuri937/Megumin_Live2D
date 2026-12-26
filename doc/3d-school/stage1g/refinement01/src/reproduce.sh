#!/bin/zsh
# Restore the local R2 in a new scratch folder, never overwriting the delivery.
set -euo pipefail
if (( $# != 1 )); then
    print -u2 "Usage: zsh reproduce.sh <absolute path to meshoptimizer 0.24.0>"
    exit 2
fi
src=${0:A:h}
lib=${1:A}
r1="$src/../../round1/model/Megumin_04_Head_R1.glb"
work=$(mktemp -d "${TMPDIR:-/tmp}/head-04-revision.XXXXXX")
print "Reproduction folder $work"
cd "$work"
prefix=$(brew --prefix)
clang++ -std=c++17 -O3 -I"$prefix/include" -L"$prefix/lib" "$src/refine.cpp" -lpng -lturbojpeg -o refine
node - "$r1" "$lib" <<'JS' | ./refine
const fs=require('node:fs'),assert=require('node:assert/strict');
const file=fs.readFileSync(process.argv[2]);
assert.equal(require('node:crypto').createHash('sha256').update(file).digest('hex'),'af316743785c972338cf158d05059f3b1a07ea72ab6185516bb685cf55a65a92');
const {MeshoptDecoder:m}=require(process.argv[3]);
const n=file.readUInt32LE(12), gltf=JSON.parse(file.subarray(20,20+n)), bin=file.subarray(28+n);
m.ready.then(async()=>{
  for(const v of gltf.bufferViews){
    const ext=v.extensions?.EXT_meshopt_compression;
    const {byteOffset=0,byteLength}=ext||v;
    const data=bin.subarray(byteOffset,byteOffset+byteLength);
    const raw=ext?Buffer.alloc(v.byteLength):data;
    if(ext)m.decodeGltfBuffer(raw,ext.count,ext.byteStride,data,ext.mode,ext.filter);
    if(!process.stdout.write(raw))await require('node:events').once(process.stdout,'drain');
  }
});
JS
node "$src/pack.cjs" "$r1" "$work" "$work/Megumin_04_Head_R2.glb" "$lib"
node "$src/viewer/build.cjs" "$r1" "$work/Megumin_04_Head_R2.glb" "$work/compare.html" "$lib"
cmp "$work/Megumin_04_Head_R2.glb" "$src/../model/Megumin_04_Head_R2.glb"
cmp "$work/compare.html" "$src/../review/compare.html"
print "Identical GLB and HTML"
