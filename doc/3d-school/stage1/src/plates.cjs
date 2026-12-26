/* Contact sheets assembled from the model stills, with orthographic crops only. */
const fs=require('fs'),path=require('path'),sharp=require('sharp')
const d=path.resolve(__dirname,'..'),p=path.join(d,'proof'),r=path.join(d,'review')
const read=f=>JSON.parse(fs.readFileSync(path.join(r,f+'.json')))
const m=read('proportions'),a=read('mesh'),view=read('scan')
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
 mm(w-46,50,'STAGE  01    /    '+idx,19,wine,'end')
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
async function hero(){
 page(1960,1256,'惠惠   /   红魔校服','静态造型评审      ·      魔导帽、双鬓与宽袖大衣','01')
 rect(46,168,816,960,'#EFE9E7');photo('cycles/bust-32',46,168,816,960)
 rect(888,168,1026,960,'#F1EFF1')
 for(let [i,f] of ['01_FRONT','03_BACK'].entries()){
   const x=888+i*513;photo('cycles/'+f,x,168,513,960)
 }
 for(let [x,n,t] of [[46,'01','帽下近景'],[906,'02','整装正面'],[1419,'03','整装背面']]){
   mm(x,1165,n,18,wine);text(x+45,1166,t,21,ink,550)
 }
 bottom('同一份 Blender 母版渲染。左侧为附加近景，右侧两图沿用第 0 阶段正交相机。','CYCLES    /    1D')
 await save('01_overview')
}
async function hair(){
 page(2048,1356,'短发、外翘与长鬓','上排看发型体积，下排看帽檐与眼神','02')
 const cap=[0,-45,45,90],bare=[0,45,90,180]
 for(let i=0;i<4;i++){
   const x=46+i*493
   rect(x,163,477,552,i%2?blue:pale)
   photo('bare/turn_'+bare[i],x,163,477,552)
   mm(x,752,String(bare[i])+'°',20,wine);text(x+95,752,['刘海与领口','鬓发弧度','耳前与侧颏','后脑与发尾'][i],22,ink,500)
   rect(x,782,477,447,i%2?pale:blue)
   photo('cap/turn_'+cap[i],x,782,477,447)
   mm(x,1265,cap[i]+'°',20,wine);text(x+95,1265,['正面戴帽','角色右侧','角色左侧','正侧面'][i],22,ink,500)
 }
 bottom('中央发束斜落，双鬓从颊侧绕过翻领，在胸扣两旁收尖。角度表示相机位置。','ORTHOGRAPHIC    /    1B')
 await save('02_hair')
}
async function grid(file,no,title,caption,cells,n,cw,ch,foot){
 const rows=Math.ceil(cells.length/n);page(92+cw*n,250+rows*(ch+49),title,caption,no)
 for(const [i,q] of cells.entries()){
   const [f,t,k=1,fx=.5,fy=.5,col,black]=q,x=46+i%n*cw,y=164+Math.floor(i/n)*(ch+49),w=cw-6
   rect(x,y,w,ch,col||((i+Math.floor(i/n))%2?blue:pale))
   photo(f,x,y,w,ch,k,fx,fy,black)
   text(x+w/2,y+ch+30,t,19,ink,500,'middle')
 }
 bottom(foot);await save(file)
}
async function measures(){
 page(1960,1270,'正交比例核对','含帽总高 1,640 mm     ·     靴底对齐     ·     单位 mm','03')
 const y=170,h=930
 rect(46,y,500,h,blue);photo('cycles/01_FRONT',46,y,500,h)
 const levels=[['帽顶',1640],['前檐',1440],['瞳线',1329.6],['下巴',1237],['胸扣',1100],['腰扣',875],['裙底',684.714],['腿装',613.02],['靴口',345],['后中',319.708],['前尖',201.99],['地面',0]]
 levels.forEach(([name,z],i)=>{
    let y0=y+(1720-z)*h/1800,yy=y0+(i===8?-13:i===9?13:0)
    line(295,y0,530,y0,'#B89189',1.3,'5 4');line(530,y0,567,yy,'#B89189',1.3)
    text(578,yy+7,name,20,ink,550);mm(749,yy+7,z.toFixed(1),20,wine,'end')
 })
 const r0=815,ws=357
 const input=[['../../stage0/reference/neutral.png',2250,1500,749,420.2,107.02,'现役默认态'],
 ['../../../../Megumin_3D_Reference/01_views_and_details/03_detail_head_face_hat.jpg',756,1344,185.28,226.72,67.394,'设定图 03'],
 ['detail/face_0',1300,1300,650,650+(1367-1329.6)*1300/365,89*1300/365,'本轮三维模型']]
 for(let [i,[f,ih,iw,cx,cy,ipd,t]] of input.entries()){
   let x=r0+i*(ws+14),yy=170,h=382,s=115/ipd
   rect(x,yy,ws,h,blue);photo(f,x,yy,ws,h,s*ih/h,cx/iw,(cy+12/s)/ih)
   line(x,yy+h/2-12,x+ws,yy+h/2-12,'#A38086',1,'5 8')
   text(x+ws/2,591,t,22,ink,550,'middle')
 }
 text(r0,638,'只按瞳心对齐与等比缩放。原型头部为正视，服装姿态各异。',20,sub)
 line(r0,673,1912,673)
 const F=m.face
 for(let [i,[name,num,hint]] of [
   ['帽檐宽 × 深','625 × 590','前缘中点高于外翼 90 mm'],
   ['发顶与含帽高度','1,510 / 1,640','以发顶计约 5.53 头身'],
   ['虹膜中心距', '89.0','平涂红色质心约 '+F.orthographic.eye.ipd_mm.toFixed(1)+' mm'],
   ['下半脸高宽比',F.H_over_W.toFixed(3),'唇缝至颏 33 mm，嘴线处脸宽 104 mm'],
   ['眼线到嘴线的占比',(100*F.mouth_fraction).toFixed(1)+'%','分母为眼线至下巴的垂距'],
   ['露颈宽度', '56.2 – 57.8','与瞳距之比约 0.63 – 0.65']
 ].entries()){
   const y=728+i*69
   text(r0,y,name,23,ink,550);mm(r0+487,y,num,23,wine,'end');text(r0+540,y,hint,21,sub)
   if(i<5)line(r0,y+23,1912,y+23)
 }
 text(48,1158,'固定镜头 01_FRONT',22,ink,600);text(306,1158,'投影面宽度与高度均按同一比例换算。',21,sub)
 bottom('图 03 用于辨识度核对。描线、透视与发型差异会影响读数，低清点位不用于最终脸部误差签收。','MEASUREMENTS   /   S0 → S1')
 await save('03_scale')
}

async function sheets(){
 await hero(); await hair(); await measures()
 const view=(f,angles,s=1)=>angles.map(x=>[f+'_'+x,x+'°',s])
 await grid('04_turn','04','全身环视','每 15° 一张   /   共 24 个正交视图',view('spin/view',Array.from({length:24},(_,i)=>i*15)),6,324,508,'所有图均读取同一份母版。请沿顺序观察手套、裙摆、披肩编绳和外套内衬。')
 await grid('05_layers','05','八种分件组合','自左向右依次为内搭、加帽、加大衣、大衣加帽',Array.from({length:8},(_,i)=>[0,180].map(x=>['config/set'+i+'_'+x,(x?'背':'正')+'   ·   '+['内搭','帽','大衣','大衣＋帽','披肩','披肩＋帽','大衣＋披肩','整装'][i]])).flat(),8,263,510,'第二排叠加披肩。内搭用于检查接缝与遮挡，双鬓依照整装时的胸扣位置定形。')
 await grid('06_study','06','眼眶和发型的构造','依次查看眼眶、三个代表发束、发型灰模和戴帽效果',
   [...view('study/orbit',[0,45,90]),...view('study/strand',[0,45,90]),...view('study/mass',[0,45,90]),...view('cap/turn',[0,45,90])],
   3,474,389,'灰模中隐藏了明暗细线。发冠、中央刘海、侧面外翘与长鬓以实体截面构成。')
 await grid('07_pitch','07','帽檐对视线的影响','相机绕整装模型俯仰，头和颈保持静止',
    [...['low','high'].flatMap(t=>[-75,-45,0,45,75].map(i=>['tilt/'+t+'_'+i,(t==='low'?'仰视':'俯视')+' 15°  /  '+i+'°',1.16,.5,.415])),
     ['tilt/hold_-37.5','留出角  −37.5°',1.21,.5,.39],['tilt/hold_37.5','留出角  +37.5°',1.21,.5,.39],
     ['spin/top_0','正上方'],['cycles/06_FULL','全身透视'],['cycles/07_HALF','半身透视']],
     5,430,431,'第二排两端的眼睛被实体帽檐遮挡。第三排前两幅使用 12° 俯视，双瞳仍可见。')
 const angles=Array.from({length:13},(_,i)=>15*i-90)
 for(let k of ['bare','cap']){
   let arr=[...angles,135,180].map(i=>[k+'/turn_'+i,i+'°',k==='cap'?1.25:1,.5,k==='cap'?.40:.5])
   await grid('08_'+k,'08  /  '+(k==='cap'?'B':'A'),k==='cap'?'戴帽转角':'脱帽转角','从角色右侧转到左侧，再看后脑与发尾',arr,5,408,446,'前半圈按 15° 取样。正投影相机，仅旋转视点，未进行视角修形。')
 }
 await grid('09_comparison','09','修改前后','上排为早期渲染，下排为本轮母版',
 [['history/early_hair','第一轮  ·  侧发遮眼',1.29,.49,.46],['history/pre_neck','第二轮  ·  颈宽 82 mm'],['history/early_angle','第一轮  ·  侧面开襟'],['history/pre_hem','第二轮  ·  后摆接缝',2.85,.25,.754],
 ['bare/turn_90','露出近眼与耳廓',1.23,.49,.41],['bare/turn_0','缩窄颈部并重接翻领'],['spin/view_45','开襟处露出粉裙'],['detail/coat_180','收平侧褶与红衬交界',2.85,.25,.754]],4,456,595,'前后图保留各轮材质与原有取景。第一列仅看遮挡，第二、四列使用相同构图。')
 await grid('10_outfit','10','袖口、腿装与大衣','模型分件核对   /   角度指观察方向',
    [['detail/hand_0','无指手套与手背方孔'],['spin/view_180','掌心与指缝',4.15,.275,.527],['detail/boots_0','靴口和绳结'],['detail/boots_150','鞋跟和靴筒'],
    ['detail/coat_0','正面里衬'],['detail/coat_90','侧面开襟'],['detail/coat_140','侧后片'],['detail/coat_180','后中与两侧前尖'],
    ['config/set0_0','内搭正面'],['config/set0_90','内搭侧面'],['config/set0_180','内搭背面'],['cycles/05_TOP','帽尖朝角色后右',1.12,.5,.5]],
    4,440,466,'角色右腿白绷带，左腿灰紫袜，背视左右反转。腰带向角色左侧降低。')
}
async function variants(){
 const ab=(name,x,s=1,fy=.5,black=false)=>['A','B'].map(l=>['ab/'+name+l+'_'+x,name.slice(0,2)+'   '+l+'   /   '+x+'°',s,.5,fy,null,black])
 await grid('11_AB','11','四组造型对照','相邻两图比较 A 与 B，选择记录见评审说明',
    [...ab('A1',0,1.68,.297,true),...ab('A1',45,1.68,.297,true),
    ...ab('A2',90),...ab('A2top',0),...ab('A3',45),...ab('A3',90),
    ...ab('A4',0),...ab('A4',90)],
    4,446,385,'从上到下依次比较帽宽、帽深、口鼻前移量和裙长。每组只改一个变量。')
 await grid('12_lift','12','前檐上仰量对照','俯视 15°   /   上排为平涂，下排有基础明暗',
   ['flat','toon'].flatMap(f=>[0,45,75].flatMap(x=>ab('A2'+f,x,1.32,.442))),
   6,367,392,'观察没有阴影时是否仍然挡眼。向上调整前檐对大侧角的效果有限。')
 await grid('13_profile','13','口鼻截面对照','同一眼眶，鼻唇前后相差 3 mm',
    ['A3','A3cap'].flatMap(f=>(f==='A3'?[-90,-75,-45,45,75,90]:[-75,-45,45,75]).flatMap(x=>ab(f,x,f==='A3'?1.33:1.82,f==='A3'?.579:.428))),
    4,426,353,'相邻 A、B 成对。先看无发灰模的颏唇转折，再核对魔导帽与刘海的遮挡。')
}
async function sizes(){
 page(1792,1570,'实际尺寸下的辨识度','在 100% 比例查看     ·     单位为图像像素','14')
 for(let [x,y,w,h,f,bg,label] of [[46,176,840,1260,'spin/view_0','#efedf0','840 × 1260'],[914,176,420,630,'spin/view_0','#fff','420 × 630'],[1346,176,400,630,'spin/view_45','#37313b','45°'],[914,860,160,240,'spin/view_0','#fff','白'],[1110,860,160,240,'spin/view_0','#838383','中灰'],[1306,860,160,240,'spin/view_0','#000','黑'],[1502,860,160,240,'spin/view_0','grid','透明']]){
    if(bg==='grid')for(let ix=0;ix<10;ix++)for(let iy=0;iy<15;iy++)rect(x+ix*16,y+iy*16,16,16,(ix+iy)%2?'#DFDDE2':'#FBFAF8')
    else rect(x,y,w,h,bg)
    photo(f,x,y,w,h)
    text(x+w/2,y+h+31,label,19,sub,400,'middle')
 }
 text(916,1200,'160 × 240   /   最小预览',26,ink,600)
 text(916,1250,'帽翼、披肩、白绷带和深色长袜仍能从轮廓与色块分开。',21,sub)
 text(916,1292,'双瞳距离在这个尺寸约 12 px，细小高光与口线辨识度下降。',21,sub)
 text(916,1334,'此页按像素模拟，未连接桌宠，也未测试屏幕缩放或点击区域。',21,sub)
 bottom('透明样张叠在棋盘底纹上。原始渲染保留透明通道。')
 await save('14_scale_test')
}
async function align(){
 const pairs=[['front','正面','01_FRONT'],['left','角色左侧','04_LEFT'],['back','背面','03_BACK'],['right','角色右侧','02_RIGHT']]
 await grid('15_aligned','15','校准底图与三维模型','每对左侧为第 0 阶段底图，右侧为本轮 Blender 渲染',
 pairs.flatMap(([file,label,cam])=>[['../../stage0/rig/'+file,label+'   /   校准底图',1,.5,.5,'#ECEFF4'],['cycles/'+cam,label+'   /   三维模型',1,.5,.5,'#ECEFF4']]),
 4,574,750,'同一地面、总高、正交尺寸和相机朝向。侧面与背面用来核对体积，保留设定图和三维体块的差异。')
}
async function main(){await sheets();await variants();await sizes();await align()}
main().catch(e=>{console.error(e);process.exitCode=1})
