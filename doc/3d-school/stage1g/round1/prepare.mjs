// 从 round1 运行。正面锁定，其他三图等比配准后仅裁白边。
import fs from 'node:fs'
import assert from 'node:assert/strict'
import {execFileSync as run} from 'node:child_process'
import {createHash} from 'node:crypto'
const sha=b=>createHash('sha256').update(b).digest('hex')
const locked='b7d7cabda1966447c79aaf0d0f072c86a7fdf2b71fb3afa8cc35384acec2350e'
assert.equal(sha(fs.readFileSync('../refined/04/front.png')),locked)
const transforms={
  front:['../refined/04/front.png',1254,0,0,[64,534,771,1195]],
  left:['art/left2/left.png',1283,17,7,[74,525,756,1180]],
  right:['art/right/right.png',1284,17,6,[71,526,756,1176]],
  back:['art/back/back.png',1263,4,9,[72,null,null,1195]]
}
const views={}
for(const [role,[source,size,x,y,ys]] of Object.entries(transforms)){
 const raw=fs.readFileSync(source),file='inputs/'+role+'.png'
 assert.equal(raw.readUInt32BE(16),1254)
 assert.equal(raw.readUInt32BE(20),1254)
 const out=role==='front'?raw:run('ffmpeg',['-loglevel','error','-i',source,'-vf','format=rgb24,scale='+size+':'+size+':flags=lanczos,crop=1254:1254:'+x+':'+y,'-frames:v','1','-c:v','png','-compression_level','9','-f','image2pipe','pipe:1'],{maxBuffer:6e6})
 if(fs.existsSync(file))assert(sha(out)===sha(fs.readFileSync(file)))
 else fs.writeFileSync(file,out,{flag:'wx'})
 assert(out.length<20*1024*1024)
 const rgb=run('ffmpeg',['-v','error','-i',file,'-pix_fmt','rgb24','-f','rawvideo','pipe:1'],{maxBuffer:7e6})
 let xl=1254,yt=1254,xr=0,yb=0
 for(let n=0;n<1254*1254;n++){
   if(rgb[3*n+1]>190)continue
   const a=n%1254,b=Math.floor(n/1254)
   xl=Math.min(xl,a);xr=Math.max(xr,a);yt=Math.min(yt,b);yb=Math.max(yb,b)
 }
 assert(Math.min(xl,yt,1253-xr,1253-yb)>45)
 const marks=ys.map(v=>v==null?null:Math.round(v*size/1254-y))
 views[role]={file,source,sha256:sha(out),sha256_source:sha(raw),bytes:out.length,scaled_width:size,crop_xy:[x,y],bbox:[xl,yt,xr,yb],estimated_y_crown_eye_chin_tip:marks}
 console.log(role,out.length,[xl,yt,xr,yb],marks,sha(out))
}
assert.equal(views.front.sha256,locked)
const manifest={selection:'04',tool:'tripo_multiview_to_model',settings:{"family":"hd","model_version":"v3.5-20261108","geometry_quality":"detailed","face_limit":5000000,"quad":false,"texture":true,"texture_quality":"detailed","pbr":false,"delight":false,"generate_parts":false},estimated_credits:65,direction:'left = nose toward screen left. right = nose toward screen right.',views}
const contents=JSON.stringify(manifest,null,2)+'\n'
if(fs.existsSync('records/inputs.json'))assert.equal(fs.readFileSync('records/inputs.json','utf8'),contents)
else fs.writeFileSync('records/inputs.json',contents)
