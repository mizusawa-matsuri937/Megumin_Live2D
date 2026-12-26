/* Contact sheets assembled from the model stills, with fixed crops and identical framing across versions. */
const fs=require('fs'),path=require('path'),sharp=require('sharp')
const d=path.resolve(__dirname,'..'),p=path.join(d,'proof'),r=path.join(d,'review')
const read=f=>JSON.parse(fs.readFileSync(path.join(r,f+'.json')))

const paper='#FBF9F5',ink='#302833',sub='#706771',wine='#992F46',gold='#B48148',rule='#D4C9C4',pale='#F0ECEA',blue='#EEECF0'
let out='',id=0,W,H
function text(x,y,t,pt=21,c=ink,bold=400,orient='start',font='Hiragino Sans GB, sans-serif',track=0){
 out+='<text x="'+x+'" y="'+y+'" font-family="'+font+'" text-anchor="'+orient+'" font-size="'+pt+'" letter-spacing="'+track+'" font-weight="'+bold+'" fill="'+c+'">'+String(t).replace(/&/g,'&amp;').replace(/</g,'&lt;')+'</text>'
}
function mm(x,y,t,pt=18,c=sub,o='start'){text(x,y,t,pt,c,400,o,'Menlo, monospace')}
function rect(x,y,w,h,c=paper){out+='<rect x="'+x+'" y="'+y+'" width="'+w+'" height="'+h+'" fill="'+c+'"/>'}
function line(x,y,u,v,c=rule,w=1,dash=''){out+='<line x1="'+x+'" y1="'+y+'" x2="'+u+'" y2="'+v+'" stroke="'+c+'" stroke-width="'+w+'" stroke-dasharray="'+dash+'"/>'}
function page(w,h,title,suffix,idx){
 W=w;H=h;out='<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="'+w+'" height="'+h+'"><defs><filter id="blk" color-interpolation-filters="sRGB"><feColorMatrix type="matrix" values="0 0 0 0 .14 0 0 0 0 .11 0 0 0 0 .15 0 0 0 1 0"/></filter></defs>'
 rect(0,0,w,h);rect(46,31,11,24,wine);text(72,51,'MEGUMIN   /   SCHOOL UNIFORM',19,wine,650,'start','Helvetica Neue, sans-serif',2.8)
 text(45,108,title,43,ink,650);text(w-46,105,suffix,22,sub,400,'end')
 mm(w-46,50,'STAGE  1E    /    '+idx,19,wine,'end')
 line(46,136,w-46,136,ink,1.6)
}
function photo(f,x,y,w,h,scale=1,fx=.5,fy=.5,black=false){
 const file=f.includes('.') && (f.endsWith('.png')||f.endsWith('.jpg'))?f:f+'.png'
 const path0=path.resolve(p,file),buf=fs.readFileSync(path0),jpg=file.endsWith('.jpg')
 const iw=jpg?1344:buf.readUInt32BE(16),ih=jpg?756:buf.readUInt32BE(20)
 const z=scale*h/ih,clip='pic'+(++id)
 out+='<defs><clipPath id="'+clip+'"><rect x="'+x+'" y="'+y+'" width="'+w+'" height="'+h+'"/></clipPath></defs><g clip-path="url(#'+clip+')"><image '+(black?'filter="url(#blk)" ':'')+'x="'+(x+w/2-z*iw*fx)+'" y="'+(y+h/2-z*ih*fy)+'" width="'+z*iw+'" height="'+z*ih+'" xlink:href="data:image/'+(jpg?'jpeg':'png')+';base64,'+buf.toString('base64')+'"/></g>'
}
function bottom(t,last='STATIC   /   BLENDER 5.3'){
 line(46,H-68,W-46,H-68)
 text(46,H-27,t,21,sub);mm(W-46,H-27,last,18,sub,'end')
}
async function save(name){
 const svg=Buffer.from(out+'</svg>');out=''
 await sharp(svg).png({compressionLevel:7}).toFile(path.join(r,name+'.png'))
 console.log(name)
}

const file=(n,k)=>'native/'+n+'/head_'+k
async function compare(tilt){
 const views=tilt?['0_15','45_15','0_25','60_25','0_35']:['0_0','45_0','60_0','75_0','90_0']
 page(2260,1164,tilt?'从上方看眼神与下巴':'从正面到侧脸','同机位 · 同照明 · 脱帽正交近景',tilt?'02':'01')
 views.forEach((s,j)=>{
   const [x,y]=s.split('_'),left=140+j*416
   text(left+205,181,(x==='0'?'正面':x+'°')+(tilt?'  /  俯视 '+y+'°':''),25,ink,550,'middle')
   for(const [i,n] of ['1D','1E'].entries()){
     let top=205+441*i
     rect(left,top,407,430,blue)
     photo(file(n,s),left,top,407,430,1.07,.5,.493)
     if(j===0){
       rect(48,top+170,52,4,i?wine:sub)
       mm(48,top+220,n,39,i?wine:sub)
       text(48,top+257,i?'修订':'原版',21,i?wine:sub,600)
     }
   }
 })
 bottom(tilt?'上排为原版，下排为修订。请对照外眼角的斜率、颊部转折与唇下留白。':'正面对照眼距与浅笑。斜侧看远眼的遮挡，正侧看鼻尖、口角和颏底的衔接。','CYCLES    /    1920 PX')
 await save(tilt?'pitch':'profile')
}
async function hold(){
 page(1860,1398,'留出机位的复核','头部定形后首次取景 · 85 mm 透视','03')
 const angles=['-21.5_7','39_18.5','-52.5_28','67.5_-11','-83_12.5','98_-5']
 angles.forEach((a,i)=>{
   const x=48+590*(i%3),y=159+580*Math.floor(i/3)
   const [h,v]=a.split('_')
   rect(x,y,582,516,blue);photo(file('1E',a+'_85mm'),x,y,582,516,1.04,.50,.497)
   text(x+290,y+553,'方位 '+h+'°     /     '+(+v>0?'俯视 ':'仰视 ')+Math.abs(+v)+'°',23,ink,500,'middle')
 })
 bottom('右上留意远嘴角下的斜影与发边窄片，右下是越过正侧面后，近眼和耳廓的遮挡。','CYCLES    /    24 mm SENSOR')
 await save('holdout')
}
async function live(){
 page(1900,1590,'原型与两版网格的同尺度对照','只比较变化方向 · 每行不单独缩放','04')
 const sizes=['原始校服  /  Live2D','1D  /  原版','1E  /  修订']
 const H=414, step=435, span=224
 const unit=1640/3904
 for(let c=0;c<3;c++) {
   const x=249+c*536
   text(x+263,185,sizes[c],25,c===2?wine:ink,600,'middle')
   for(let i=0;i<3;i++){
     const y=210+i*step
     rect(x,y,526,H,blue)
     const n=i===0?'+00':i===1?'-15':'-30',p=[0,15,25][i]
     if(!c){
       photo('../samples/head/x+00_y'+n,x,y,526,H,660*unit/span,358.018/720,(250.395+20.6/unit)/660)
       mm(47,y+176,'X  0',22,wine);mm(47,y+211,'Y  '+n,24,wine)
       text(47,y+255,'相机  '+(p?'俯视 '+p+'°':'平视'),21,sub)
     }else photo(file(c===1?'1D':'1E','0_'+p),x,y,526,H,376/span,.5,.5+41/376)
   }
 }
 bottom('按第 0 阶段全高换算并在中性眼线处对齐。左列保留原帽，后两列摘帽。Y 为参数值，三维视角仅用于比较。','224 mm   /   ROW')
 await save('live')
}
async function studies(){
 page(2152,1594,'三套独立头型','沿用 1D 发型与头身尺度 · 同一闭口表情','05')
 const tags=['原版','保守','软颊','收颏']
 ;[0,30,45,60,75,90].forEach((a,i)=>mm(326+330*i,182,a+'°',22,sub,'middle'))
 ;['1D','A','B','C'].forEach((s,i)=>{
   const y=202+330*i
   rect(160,y,1980,330,blue)
   photo('../review/r1side',160,y,1980,330,4,.5,(i+.5)/4)
   mm(52,y+151,s,38,i===1?wine:ink)
   text(52,y+196,tags[i],21)
 })
 bottom('选择 A 继续调整。B 的口唇体积过重，C 的下巴后收过多。后续把颏底、唇角和眼眶拆开调整。','01   /   STUDIES')
 await save('candidates')
}
function stroke(points,color,width=4){
 out+='<polyline points="'+points.map(p=>p.join(',')).join(' ')+'" fill="none" stroke="'+color+'" stroke-width="'+width+'" stroke-linecap="round" stroke-linejoin="round"/>'
}
async function curves(){
 const b=read('measure_base'),e=read('measure_final'),src=[b,e],co=['#79828F',wine]
 page(1880,1080,'同一张脸，俯视时怎样缩短','头部三角网格的真实截线 · 正交投影','06')
 text(50,201,'鼻尖至颏底',30,ink,600);text(316,201,'左为前方  /  毫米',20,sub)
 const X=f=>137+(126-f)*8, Y=z=>247+(1318-z)*8
 ;[1310,1304,1290,1270,1258,1241,1237].forEach(z=>{
   line(132,Y(z),615,Y(z),rule,1,'4 5');mm(115,Y(z)+6,z,17,sub,'end')
 })
 src.forEach((v,i)=>{
   let r=v.profile.silhouette.filter(z=>z[0]<=1318)
   stroke([...r.slice().reverse().map(([z,f])=>[X(f),Y(z)]),...r.filter(a=>a[2]>67).map(([z,f,h])=>[X(h),Y(z)])],co[i])
 })
 ;['鼻尖','唇线','颏底'].forEach((s,i)=>{
   let k=['nose','mouth','chin_bottom'][i],p=e.profile.xyz[k]
   line(X(-p[1])+9,Y(p[2]),540,Y(p[2]),wine,1)
   text(553,Y(p[2])+6,s,21,wine,500)
 })
 line(667,165,667,963)
 text(720,201,'唇颏高 ÷ 唇线处脸宽',30,ink,600)
 for(let i=0;i<2;i++){
   line(1400+i*200,191,1452+i*200,191,co[i],5)
   text(1468+i*200,199,['1D  原版','1E  修订'][i],22,co[i],600)
 }
 const j=v=>822+26.6*v,k=v=>282+3050*(.36-v)
 ;[.36,.34,.32,.30,.28,.26].forEach(n=>{line(j(0),k(n),j(35),k(n),rule);mm(790,k(n)+6,n.toFixed(2),19,sub,'end')})
 src.forEach((t,i)=>{
   const front=t.front.slice(1)
   stroke(front.map(q=>[j(q.elevation),k(q.H_over_W)]),co[i])
   front.forEach(q=>{
     const x=j(q.elevation),y=k(q.H_over_W)
     out+='<circle cx="'+x+'" cy="'+y+'" r="6" fill="'+co[i]+'"/>'
     mm(x,y+(i?34:-17),q.H_over_W.toFixed(3),20,co[i],'middle')
     if(!i)mm(x,667,q.elevation+'°',20,sub,'middle')
   })
 })
 line(720,704,1812,704)
 text(720,757,'颏底往上量，三个高度的脸宽怎样变？',25,ink,550)
 ;['正面','25%','50%','75%','唇线','唇颏高'].forEach((s,i)=>text(750+i*190,818,s,20,sub,450,'middle'))
 src.forEach((v,i)=>{
   const q=v.front[1]
   ;[i?'1E':'1D',...Object.values(q.widths_mm),q.H].forEach((n,c)=>mm(750+190*c,873+i*56,c?n.toFixed(2):n,23,co[i],'middle'))
 })
 bottom('两版正面唇颏高均为 33 mm。新版 10° 时仍微升，15° 后下降。35° 时下巴明显缩短，需结合头像判断。','FACE.HEAD   /   ORTHO')
 await save('geometry')
}
async function cuts(){
 const d=read('sections')
 page(1860,1168,'下半脸的截面','原始网格直接切片 · 各行保持相同尺度','07')
 const col=['#79828F',wine]
 ;['1D  原版','1E  修订'].forEach((s,i)=>{line(1395+209*i,177,1450+209*i,177,col[i],4);text(1460+209*i,185,s,21,col[i])})
 text(49,189,'水平截面   /   上方为面前',25,ink,550)
 ;[1252,1266,1282].forEach((h,j)=>{
   const x=341+585*j
   mm(x,234,'Z '+h+' mm',20,sub,'middle')
   line(x-269,515,x+269,515,rule,1,'4 4')
   line(x,255,x,590,rule,1,'4 4')
   ;['base','final'].forEach((n,i)=>{
     for(let segment of d[n].horizontal[h])stroke(segment.map(([u,v])=>[x+2.34*u,515-2.34*v]),col[i],3)
   })
 })
 line(46,607,1814,607)
 text(49,657,'垂直截面   /   从正中面向一侧旋转，图左为前方',25,ink,550)
 ;[0,20,45].forEach((ang,j)=>{
   const x=91+585*j
   mm(x+34,711,ang+'°',22,sub,'middle')
   for(const z of [1241,1258,1270,1304]){
     const y=724+(1311-z)*4.34
     mm(x+25,y+5,z,15,sub,'end');line(x+40,y,x+509,y,rule,1,'4 4')
   }
   ;['base','final'].forEach((n,i)=>{
     let sec=d[n].oblique[ang],a=sec.filter(([z])=>z<=1311)
     let X=v=>x+47+(130-v)*4.34,Y=z=>724+(1311-z)*4.34
     stroke(a.slice().reverse().map(([z,v])=>[X(v),Y(z)]).concat(a.filter(([z,v,w])=>w>=24).map(([z,v,w])=>[X(w),Y(z)])),col[i],3)
   })
 })
 bottom('水平截面显示颏底与两颊的连接。下排是沿头部竖轴旋转的剖切平面，唇缝处会切到口腔内壁。','X, F, Z   /   mm')
 await save('sections')
}
;(async()=>{if(process.argv.includes("--sections"))return cuts();await cuts();await compare(false);await compare(true);await live();await hold();await studies();await curves()})().catch(e=>{console.error(e);process.exitCode=1})
