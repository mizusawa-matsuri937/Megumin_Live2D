#!/usr/bin/env node
// 仅本地验证。没有网络、账户、上传或提交操作。
import { strict as assert } from 'node:assert'
import { createHash } from 'node:crypto'
import { execFileSync as run } from 'node:child_process'
import { readFileSync, readdirSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { resolve } from 'node:path'
const dir = fileURLToPath(new URL('../',import.meta.url))
const read = p=>readFileSync(resolve(dir,p))
const record = key=>JSON.parse(read('records/'+key+'.json'))
const sha = b=>createHash('sha256').update(b).digest('hex')
const p=record('proposal'), m=record('mcp')
assert.equal(p.phase,'A')
assert.equal(p.approved,false)
assert.deepEqual([p.uploaded,p.submissions,p.spent_credits],[0,0,0])
assert.equal(p.sources.length,7)
assert.deepEqual(p.sources.map(s=>s.file), [
  "Megumin_3D_Reference/00_live2d_originals/live2d_face_hat_closeup.png",
  "doc/3d-school/head-reference-pack/01_head_orthographic_turnaround_hatless.jpg",
  "doc/3d-school/head-reference-pack/02_bare_skull_clay_orthographic.jpg",
  "doc/3d-school/head-reference-pack/03_profile_and_34_closeup_anatomy.jpg",
  "doc/3d-school/head-reference-pack/04_pitch_and_rear_angles_grid.jpg",
  "doc/3d-school/head-reference-pack/05_3d_figure_style_turntable_hatless.jpg",
  "doc/3d-school/head-reference-pack/06_verified_canon_hatted_refs.png"
])
for (const s of p.sources)assert.equal(sha(read('records/'+p.source_root+s.file)),s.sha256)
assert.equal(m.tool_count,40)
assert.equal(new Set(m.tool_names).size,40)
assert(m.tool_names.includes(p.tool))
const s=m.model_input_schema
assert.equal(s.additionalProperties,false)
const draftKeys=[...Object.keys(p.settings),...p.missing_until_approval]
assert(s.required.every(k=>draftKeys.includes(k)))
assert(draftKeys.every(k=>s.properties[k]))
for(const [k,v] of Object.entries(p.settings)){
  const spec=s.properties[k]
  if(spec.type==='integer')assert(Number.isInteger(v))
  else assert.equal(typeof v,spec.type)
  if(spec.enum)assert(spec.enum.includes(v))
}
assert.deepEqual(p.settings,{"family":"hd","model_version":"v3.5-20261108","geometry_quality":"detailed","face_limit":5000000,"quad":false,"texture":true,"texture_quality":"detailed","pbr":false,"delight":false,"generate_parts":false})
assert.deepEqual(Object.keys(p.views),['front','left','right','back'])
assert.deepEqual(readdirSync(resolve(dir,'inputs')).filter(n=>!n.startsWith('.')).sort(),['back.png','front.png','left.png','right.png'])
const {total_reference,...items}=p.expected_credits
assert.equal(Object.values(items).reduce((sum,i)=>sum+i,0),total_reference)
console.log('7 sources unchanged | '+m.tool_count+' MCP names | draft keys & types OK | '+total_reference+' reference credits')
function inspect(file,size){
  const arr=read(file)
  assert.equal(arr.toString('hex',0,8),'89504e470d0a1a0a')
  assert.equal(arr.readUInt32BE(16),size)
  assert.equal(arr.readUInt32BE(20),size)
  assert.equal(arr[25],2)
  const rgb=run('ffmpeg',['-v','error','-i',resolve(dir,file),'-frames:v','1','-pix_fmt','rgb24','-f','rawvideo','pipe:1'],{maxBuffer:8e6})
  const mask=new Uint8Array(size*size)
  let l=size,t=size,r=0,b=0
  for(let i=0;i<size*size;i++){
    // 用白底与主体的色差，保留脸部底色。只按暗部找连通域会把五官误算成噪点。
    if(Math.min(rgb[3*i],rgb[3*i+1],rgb[3*i+2])>=245)continue
    const x=i%size,y=Math.floor(i/size)
    l=Math.min(l,x);r=Math.max(r,x);t=Math.min(t,y);b=Math.max(y,b)
    mask[i]=1
  }
  assert(Math.min(l,t,size-r-1,size-b-1)>.05*size)
  const areas=[]
  for(let q=0;q<mask.length;q++){
    if(!mask[q])continue
    const stack=[q];mask[q]=0
    for(let h=0;h<stack.length;h++)for(let dy=-1;dy<=1;dy++)for(let dx=-1;dx<=1;dx++){
      const idx=stack[h]+dx+size*dy
      if(mask[idx]){mask[idx]=0;stack.push(idx)}
    }
    areas.push(stack.length)
  }
  areas.sort((a,b)=>b-a)
  assert(areas[0]>size*size*0.1)
  assert(!areas.slice(1).some(a=>a>size*size*0.00005),'unexpected isolated mark')
  return {bbox:[l,t,r,b],largestOther:areas[1]||0}
}
for(const [view,v] of Object.entries(p.views)){
  const bytes=read(v.file)
  assert.equal(bytes.length,v.size_bytes)
  assert(m.upload_input_schema.properties.content_type.enum.includes(v.type))
  assert(bytes.length<=m.upload_input_schema.properties.size_bytes.maximum)
  assert.equal(sha(bytes),v.sha256)
  assert.equal(sha(read(v.source)),v.sha256_source)
  console.log(view,bytes.length,'bytes',inspect(v.file,1254))
}
console.log('Offline checks only. No upload or model task.')
