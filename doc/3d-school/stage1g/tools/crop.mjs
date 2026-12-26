#!/usr/bin/env node
// 非生成式裁切。坐标均为 01 原图像素，原点在左上。仅输出到本目录的 review。
// 运行 node tools/crop.mjs。需要 Node 22+、libjpeg-turbo 的 djpeg 和 ffmpeg。
import { readFileSync, writeFileSync, existsSync } from 'node:fs'
import { execFileSync as run } from 'node:child_process'
import { createHash } from 'node:crypto'
import { fileURLToPath } from 'node:url'
import { strict as assert } from 'node:assert'
const here = fileURLToPath(new URL('../', import.meta.url))
const sha = b => createHash('sha256').update(b).digest('hex')
const file = here + '../head-reference-pack/01_head_orthographic_turnaround_hatless.jpg'
assert.equal(sha(readFileSync(file)), '85b46f37fadcae377176b43e1289a1d2384d0506121dff5eb770c9a72d577a99')
const mac = '/opt/homebrew/opt/jpeg-turbo/bin/djpeg'
const bytes = run(existsSync(mac) ? mac : 'djpeg', ['-rgb', file], {maxBuffer:6e6})
const w=1344, h=756, side=400
const offset = bytes.length - w*h*3
assert.equal(bytes.subarray(0,offset).toString(), 'P6\n1344 756\n255\n')
const rgb = bytes.subarray(offset)
const data = [
  {
    role:'front', center:157, range:[28,205,284,558],
    // 顺着肩前发束、颏下轮廓和另一侧发束绕开衣领、脖颈与领带。
    boundary:[
      [28,205],[28,427],[83,427],[84.5,449],[83.6,462],[80.8,477],[78.7,489],
      [77.8,497],[77.6,505],[78.1,514],[79.4,522],[81,528],[84,533.5],[88.3,538.2],
      [86.1,533],[84.5,526],[83.9,520],[84.6,513.1],[86.5,520],[89.8,527.5],
      [94.7,536],[100.7,542.8],[106.9,547.6],[111.7,550.7],
      [108.3,545.2],[105.2,538.3],[103.1,531],[102.1,525],[101.9,518.2],
      [105.7,524.3],[110.4,529.1],[115.6,533],[111.3,526.8],[108.5,520.7],
      [106.6,513],[105.2,501],[105.1,492],[106,480],[106.9,469],[109.4,445],
      [115,444],[121,444],[123,432.8],[127.7,437.2],[134.1,442.9],[133.4,438.6],[134.1,432.9],
      [142.3,436.9],[150.5,441.1],[155,443],[157,443.5],[159.8,442.9],
      [164.5,441],[172.5,437.1],[180.8,432.8],[181.6,438.6],[180.9,442.9],
      [187.1,437.5],[191.8,432.9],[193,444],[201,445],[205.8,445],[207.5,466],[209.2,481],
      [210.3,493],[210,506],[208,518],[205.2,525.3],[199.3,533.2],
      [204.9,528.5],[209.3,523.7],[213.1,518.1],[212.8,526.7],[211.2,535.1],
      [208.1,543.4],[202.9,550.5],[209,546.8],[216.2,540.8],[221.3,534.1],
      [226,526.4],[228.8,520],[230.2,513.6],[230.8,520.7],[230.2,529],
      [227.2,538.2],[231.8,531.8],[235.1,523.6],[236.9,513.4],[236.8,497],
      [235,481.9],[231.6,461],[230.2,446],[231.6,426.6],[284,426.6],[284,205]
    ]
  },
  {
    role:'left', center:936, range:[813,205,1056,558],
    // 鼻尖指向画面左方。保留耳朵、下颌线、耳前短束及其后的长束。
    boundary:[
      [813,205],[813,445.2],[883,445.2],[888,451],[892.4,447.3],[897,443.1],
      [903,437.4],[907.2,432.9],[911.2,427.2],[909.8,436.5],[908.3,445],[906.4,453],
      [903.9,462],[900,473.8],[895.8,483],[890.7,493.6],[885,505.7],
      [881.2,516.8],[880,524.1],[880.6,532.8],[882.9,539.3],[882.8,531.9],
      [884.2,524.6],[886.6,519.1],[885.2,529.9],[885.5,536.1],[887.5,543.8],
      [890.6,549.8],[894.5,554.3],[893.8,547.2],[894.2,539.7],[896,531.6],
      [898.7,524.2],[902.3,518],[901.6,523.7],[902,531.7],[905,539.5],
      [905.1,531.8],[906.3,523.2],[909.5,512.3],[913.2,503.3],[918.2,493],
      [923.3,482],[927.4,472.1],[931.4,460.2],[934.3,448.6],[936.4,435.5],
      [937.9,411],[937.9,391.7],[943.8,391.5],[947.2,400.4],[949.3,408],
      [949,415],[947.2,423.3],[944,431.1],[950.6,424.6],[954.5,419.1],
      [956.9,429.6],[959.5,436],[962.8,438.8],[962.2,430.8],[965.4,436.4],[970,439],[976.7,436],
      [984,437],[1056,437],[1056,205]
    ]
  }
]
function inPolygon(x,y,points) {
  let inside=false
  for(let i=0,j=points.length-1;i<points.length;j=i++){
    const [u,v]=points[i], [a,b]=points[j]
    if((v>y)!=(b>y) && x < u+(a-u)*(y-v)/(b-v)) inside=!inside
  }
  return inside
}
function extract({role,range,center,boundary}){
  const [x0,y0,x1,y1]=range
  const N=w*h, bg=new Uint8Array(N), queue=[]
  // 只从图外连通的浅灰区域去掉背景和水平线，眼白、高光和肤色不按亮度抠除。
  const visit=(x,y)=>{
    if(x<x0||x>=x1||y<y0||y>=y1)return
    const n=y*w+x
    if(bg[n])return
    const r=rgb[3*n],g=rgb[3*n+1],b=rgb[3*n+2]
    if(Math.min(r,g,b)>167 && Math.max(r,g,b)-Math.min(r,g,b)<32) {
      bg[n]=1
      queue.push(n)
    }
  }
  for(let x=x0;x<x1;x++)visit(x,y0)
  for(let y=y0;y<y1;y++){visit(x0,y);visit(x1-1,y)}
  // 正面领口上方有封闭的发束间隙，也属于背景。
  if(role==='front')for(const x of [114,125,190,201])visit(x,440)
  for(let q=0;q<queue.length;q++){
    const x=queue[q]%w,y=Math.floor(queue[q]/w)
    visit(x-1,y);visit(x+1,y);visit(x,y-1);visit(x,y+1)
  }
  const canvas=Buffer.alloc(side*side*3,255)
  const ox = center-side/2, oy=184
  const inside=(x,y)=>inPolygon(x,y,boundary)
  for(let y=y0;y<y1;y++)for(let x=x0;x<x1;x++){
    const n=y*w+x
    if(bg[n])continue
    const src=3*n, dest=3*((y-oy)*side+x-ox)
    let a=1
    if(y>=390){
      // 裁切线的亚像素覆盖率。沿轮廓外侧裁切，不改变脸部的像素。
      const mask=inside(x,y)+inside(x+1,y)+inside(x,y+1)+inside(x+1,y+1)
      if(mask===0)continue
      if(mask!==4){
        let s=0
        for(let i=0;i<8;i++)for(let j=0;j<8;j++)s+=inside(x+(i+.5)/8,y+(j+.5)/8)
        a=s/64
      }
    }
    for(let ch=0;ch<3;ch++)canvas[dest+ch]=Math.round(a*rgb[src+ch]+(1-a)*255)
  }
  // 证明脸部内部未经替换、变色或拉伸。
  const [l,t,r,b]=role==='front'?[101,321,214,391]:[853,329,956,390]
  for(let y=t;y<b;y++){
    const start=((y-oy)*side+l-ox)*3
    assert(rgb.subarray((y*w+l)*3,(y*w+r)*3).equals(canvas.subarray(start,start+(r-l)*3)))
  }
  for(const [dir,size] of [['review',side],['review/crops-01',1024]]){
    const name=dir+'/'+role+(size===side?'_native':'')+'.png'
    const args=['-loglevel','error','-f','rawvideo','-pixel_format','rgb24','-video_size','400x400','-i','pipe:0']
    if(size!==side)args.push('-vf','scale=1024:1024:flags=bicubic:param0=0:param1=0.5')
    args.push('-frames:v','1','-f','image2pipe','-c:v','png','-compression_level','9','pipe:1')
    const result=run('ffmpeg',args,{input:canvas,maxBuffer:5e6})
    assert(result.length<20*1024*1024)
    writeFileSync(here+name,result)
    console.log(name, size, result.length, sha(result))
  }
}
data.forEach(extract)
