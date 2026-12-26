#!/usr/bin/env node
// 本地配准，仅从已选 2D 原稿生成 4 个独立文件。不支持上传。
import { readFileSync, writeFileSync, existsSync } from 'node:fs'
import { execFileSync as run } from 'node:child_process'
import { createHash } from 'node:crypto'
import { fileURLToPath } from 'node:url'
import { strict as assert } from 'node:assert'
const here = fileURLToPath(new URL('../',import.meta.url))
const read = n=>readFileSync(here+n)
const sha = b=>createHash('sha256').update(b).digest('hex')
const readJson=n=>JSON.parse(read('records/'+n+'.json'))
const draft = readJson('crop-check')
draft.status='awaiting_human_review'
draft.views={}
draft.omitted_views={}
draft.missing_until_approval=['idempotency_key','front','left','right','back']
draft.image_generation = 'Built-in imagegen. Individual prompt files in candidates. No Studio task.'
draft.approved=false
draft.coordinate_system='1254 px square. x right, y down. All scales uniform. Directions match Studio UI pictograms.'
const refs = {
  front: ['A3',1254,0,0,'正面。双眼平视，0° 意图。'],
  left: ['B',1184,26,8,'正侧。鼻尖向画面左，工作台 left。'],
  right: ['R',1188,56,9,'正侧。鼻尖向画面右，工作台 right。缺失面的二维推断。'],
  back: ['D3',1254,0,0,'背面。发旋与后颈层次是推断。']
}
for(const [view,[id,sz,dx,dy,label]] of Object.entries(refs)){
  const source='candidates/'+id+'/'+view+'.png'
  const file='inputs/'+view+'.png'
  const input=read(source)
  assert.equal(input.readUInt32BE(16),1254)
  assert.equal(input.readUInt32BE(20),1254)
  // 缩放侧图并扩白边，正背同尺寸直接复制。未局部拉伸、补画或水平翻转。
  const out=sz===1254?input:run('ffmpeg',['-loglevel','error','-i',here+source,
    '-vf','format=rgb24,scale='+sz+':'+sz+':flags=lanczos,pad=1254:1254:'+dx+':'+dy+':color=white',
    '-frames:v','1','-c:v','png','-compression_level','9','-f','image2pipe','pipe:1'],{maxBuffer:8e6})
  const spec=readJson('mcp').upload_input_schema
  assert(out.length>0 && out.length<spec.properties.size_bytes.maximum)
  if(existsSync(here+file))assert.equal(sha(read(file)),sha(out),'input changed, use a separate revision')
  else writeFileSync(here+file,out)
  draft.views[view]={file,source,label,prompt:'candidates/'+id+'/prompt.txt',sha256_source:sha(input),
    scaled_to_px:sz,translation_px:[dx,dy],output_px:[1254,1254],type:'image/png',size_bytes:out.length,sha256:sha(out)}
  console.log(view,id,sz+'/1254',dx,dy,out.length,sha(out))
}
writeFileSync(here+'records/proposal.json',JSON.stringify(draft,null,2)+'\n')
