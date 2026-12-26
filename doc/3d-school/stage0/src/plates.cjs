/* Vector annotation plates. All images are embedded at their original aspect ratio. */
const fs=require("fs"),path=require("path"),sharp=require('sharp');
const D=path.resolve(__dirname,'..'), R=path.resolve(D,'../../../Megumin_3D_Reference');
const json=f=>JSON.parse(fs.readFileSync(path.join(D,f)));
const c=json('rig/calibration.json'),P=json('reference/poses.json').poses,V=c.views,B=json('probe/independent.json'),T=B.stats;
const M=Object.fromEntries(c.landmarks.map(r=>[r.id,r]));
const ink='#292535',dim='#645f6a',muted='#837c85',paper='#fcfaf6',field='#edefF3',gold='#ad7042',red='#a73e47',teal='#116967',rule='#d4ced0';
const cache={};
function src(f){return cache[f]??= 'data:image/'+(f.endsWith('png')?'png':'jpeg')+';base64,'+fs.readFileSync(path.resolve(D,f)).toString('base64')}
const face=R+'/01_views_and_details/03_detail_head_face_hat.jpg',main=R+'/01_views_and_details/01_turnaround_4view_apose.jpg';
let svg='',counter=0;
function box(x,y,w,h,col,r=0){svg+='<rect x="'+x+'" y="'+y+'" width="'+w+'" height="'+h+'" rx="'+r+'" fill="'+col+'"/>'}
function txt(x,y,str,size=22,col=ink,weight=400,anchor='start',family='Hiragino Sans GB, sans-serif',ls=0){
 svg+='<text x="'+x+'" y="'+y+'" font-size="'+size+'" font-family="'+family+'" font-weight="'+weight+'" letter-spacing="'+ls+'" text-anchor="'+anchor+'" fill="'+col+'">'+str+'</text>'
}
function num(x,y,str,size=22,col=ink,a='start'){txt(x,y,str,size,col,500,a,'Menlo, monospace')}
function ln(x,y,u,v,col=rule,w=1.6,dash=''){svg+='<line x1="'+x+'" y1="'+y+'" x2="'+u+'" y2="'+v+'" stroke="'+col+'" stroke-width="'+w+'" stroke-dasharray="'+dash+'"/>'}
function circ(x,y,r,col,fill=paper,w=2.2){svg+='<circle cx="'+x+'" cy="'+y+'" r="'+r+'" stroke="'+col+'" stroke-width="'+w+'" fill="'+fill+'"/>'}
function img(f,iw,ih,x,y,k,rect){
 const id='clip'+ ++counter;
 svg+='<defs><clipPath id="'+id+'"><rect x="'+rect[0]+'" y="'+rect[1]+'" width="'+rect[2]+'" height="'+rect[3]+'"/></clipPath></defs><g clip-path="url(#'+id+')"><image width="'+(iw*k)+'" height="'+(ih*k)+'" x="'+x+'" y="'+y+'" xlink:href="'+src(f)+'"/></g>'
}
function start(w,h,bg=paper){svg='<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="'+w+'" height="'+h+'" viewBox="0 0 '+w+' '+h+'">';box(0,0,w,h,bg)}
async function finish(f,scale=1){let s=Buffer.from(svg+'</svg>');await sharp(s,{density:scale*72}).png({compressionLevel:9}).toFile(path.join(D,f+'.png'));console.log(f)}
function page(no,headline,meta){
 start(1680,1120);box(57,39,10,24,red);txt(82,58,'MEGUMIN    /    SCHOOL UNIFORM',19,red,700,'start','Helvetica Neue, sans-serif',2.5);
 num(1620,58,'STAGE 00     /     '+no+' — 04',19,dim,'end');
 txt(55,132,headline,49,ink,700);txt(1620,127,meta,22,dim,400,'end');ln(58,162,1622,162,ink,2)
}
function footer(a,b){
 ln(58,1043,1622,1043);txt(58,1084,a,20,dim);txt(1620,1084,b,20,red,500,'end')
}
function frame(v,x,top,H,clipExtra=8){
 const q=V[v],k=H/(q.box[3]-q.box[1]),y=top-q.box[1]*k,left=x-q.axis*k;
 img(main,1344,756,left,y,k,[left+q.xrange[0]*k,top-clipExtra,(q.xrange[1]-q.xrange[0])*k,H+2*clipExtra]);
 return (a,b)=>[left+a*k,y+b*k];
}
function cub(name,x,top,H,mode='normalized'){
 let q=P[mode==='normalized'?name:'neutral'].samples['128'],k=H/(q.sole-q.top),y=top-q.top*k;
 img('reference/'+name+'.png',1500,2250,x-750*k,y,k,[x-H*.3,top-25,H*.6,H+50]);return k
}
function tag(x,y,n,title){num(x,y,n,20,red);txt(x+50,y,title,25,ink,700)}
function gauge(x0,x1,y,str,col=red){
 ln(x0,y,x1,y,col,2);for(let x of [x0,x1])ln(x,y-7,x,y+8,col,2);
 const w=str.length*12+16;box((x0+x1-w)/2,y-16,w,31,paper,5);num((x0+x1)/2,y+7,str,19,col,'middle')
}
function arms(map,letters=true){
 for(const h of ['R','L']){
  const pts=['shoulder','elbow','wrist'].map(k=>map(...c.arms_xz[h][k].pixel))
  for(const [j,[x,y]] of pts.entries()){
   if(j){ln(...pts[j-1],x,y,paper,5);ln(...pts[j-1],x,y,teal,2.3)}
   circ(x,y,6,teal);circ(x,y,1.7,teal,teal)
   if(letters&&h==='R'){ln(x-6,y,x-38,y,teal,1.6);box(x-78,y-15,40,31,'#e0f0ed',5);txt(x-58,y+7,['肩','肘','腕'][j],20,teal,600,'middle')}
  }
 }
}
async function first(){
 page('01','校服正面与比例校准','以帽顶至靴底为 1,640 mm　·　图上等高换算');
 const A=236,N=634,top=276,H=676,base=top+H;
 tag(57,212,'A','图 01 · 结构主参考');tag(458,212,'B','现役 Live2D · 默认正面');
 box(58,252,364,721,field,8);box(455,252,356,721,field,8);
 const project=frame('front',A,top,H);cub('neutral',N,top,H);
 for(let y of [top,base,base-1330*H/1640,base-1100*H/1640,base-685*H/1640]){
   for(let x of [58,455]){ln(x,y,x+35,y,muted,1.35);ln(x+317,y,x+355,y,muted,1.35)}
 }
 arms(project);gauge(A-624.53*H/3280,A+624.53*H/3280,251,'625 mm');gauge(N-610*H/3280,N+610*H/3280,251,'610 mm');
 txt(A,1007,'肩、肘、腕为宽袖内的推定中心',19,teal,500,'middle');txt(N,1007,'无动作、无实时物理叠加',19,dim,400,'middle');
 tag(862,212,'C','校准建议');txt(1618,211,'单位 mm',19,dim,400,'end');
 const xs=[865,1196,1332,1470,1608];
 ['地标','原设定','图 01','实模','建议'].forEach((v,i)=>txt(xs[i],274,v,21,i===4?red:dim,600,i?'end':'start'));
 ln(866,293,1620,293,rule,1.8);
 let i=0;
 for(const [key,name] of [['brim_width','帽檐宽度'],['hat_brim_front_center','前檐中点'],['eye_line','虹膜中心'],['chin','下巴底端'],['gold_chest_clasp','胸前金扣'],['waist_belt_center','腰带方扣'],['pink_skirt_hem','裙底棕边'],['boot_fold_cuff_top','靴口外缘'],['coat_outer_tail_tips','大衣前尖']]){
   const y=333+57*i++,m=M[key];
   txt(xs[0],y,name,23); [m.old_mm,m.sheet_mm,m.live_mm,m.candidate_mm].forEach((v,k)=>num(xs[k+1],y,k===1||k===2?v.toFixed(1):v,23,k===3?red:ink,'end'));ln(866,y+18,1620,y+18);
 }
 box(862,839,760,162,'#f3ece7',12);txt(890,881,'脸部优先保留的两个关系',23,red,700);
 txt(890,928,'双瞳中心距约等于眼线至下巴的距离。',23);
 txt(890,969,'闭口线落在这段距离从上向下约 63% 的位置。',23);
 footer('图 01 为 AI 辅助四视图。右栏照实列出两套投影，建议值留待确认。','第 0 阶段   /   比例基准，未建角色白模');
 await finish('proof/01-proportions',1.25)
}
async function second(){
 page('02','四视图同高对齐','两侧以踝部定轴　·　横向比例保持不变');
 const top=292,H=620,y0=top+H,xx=[313,675,1025,1379];
 const ids=['front','right','back','left'],labels=['正面','角色右侧','背面','角色左侧'];
 box(111,261,1511,682,field,8);
 ids.forEach((s,i)=>{
  const x=xx[i],v=V[s];
  txt(x,214,labels[i],25,ink,700,'middle');frame(s,x,top,H,10);
  num(x,986,v.span_mm.toFixed(1)+' mm',24,i%2?teal:red,'middle');
  txt(x,1016,i%2?'帽檐侧投影深度':'帽檐正背投影宽度',17,dim,400,'middle');
 });
 for(let [z,label] of [[1640,'帽顶'],[1330,'眼线'],[1100,'金扣'],[875,'腰扣'],[685,'裙底'],[345,'靴口'],[0,'靴底']]){
   let y=y0-H*z/1640;
   num(95,y+6,z,18,dim,'end');svg+='<g opacity=".55">';ln(111,y,1622,y,z===0||z===1640?red:teal,1.35,z===0||z===1640?'':'6 8');svg+='</g>'
 }
 txt(54,248,'mm',16,dim);
 footer('正背帽宽相差 10.5 mm，左右侧深相差 2.5 mm。保留原差异，不横向拉伸。','右腿白绷带  /  左腿深灰紫袜  /  帽尖朝后右');
 await finish('proof/02-views',1.25)
}
async function third(){
 page('03','表演姿态与脸部基准','三张实模使用同一画幅与缩放　·　局部另按瞳距对齐');
 const x=[200,495,790];
 ['neutral','wait','pride'].forEach((k,i)=>{
   box(x[i]-138,212,276,684,field,9);cub(k,x[i],242,619,'fixed');
   txt(x[i],941,['默认正面','待机首帧','得意叉腰'][i],24,ink,700,'middle');
   num(x[i],977,['MOC DEFAULT','WAIT   0.000 s','PRIDE   1.700 s'][i],17,dim,'middle');
   num(x[i],1010,'W  '+P[k].samples['128'].width_mm.toFixed(1)+' mm',18,red,'middle')
 });
 tag(970,214,'D','面部交叉检查');
 for(const [i,key] of ['live','detail'].entries()){
   const q=c.eyes[key],cx=1120+340*i,cy=422,ipd=99,scale=ipd/q.ipd_px;
   const [u,v]=q.iris_px,xx=cx-(u[0]+v[0])/2*scale,yy=cy-q.eye_y*scale;
   box(cx-149,260,298,337,field);
   img(i?face:'reference/neutral.png',i?1344:1500,i?756:2250,xx,yy,scale,[cx-149,260,298,337]);
   for(let pos of [cy,cy+(q.mouth_y-q.eye_y)*scale,cy+(q.chin_y-q.eye_y)*scale]){
    ln(cx-148,pos,cx-110,pos,red,2);ln(cx+110,pos,cx+148,pos,red,2)
   }
   txt(cx,634,i?'图 03 · 头部设定':'实模 · 默认正面',21,dim,500,'middle');
 }
 ln(968,675,1620,675);txt(970,717,'三条标线依次指向眼线、闭口线和下巴。',22);
 txt(970,761,'面部以现役校服的上睑斜度和红瞳为准。',22);
 txt(970,805,'图 03 辅助判断颊线、刘海与脱帽发量。',22);
 box(967,859,651,139,'#ecefea',10);txt(990,902,'待机与得意只校对神态',23,teal,700);
 txt(990,947,'手势、帽檐倾斜和重心变化不写入对称 A 姿。',21);
 footer('W 为各姿态按自身可见总高归一后的帽檐投影宽度。三张图均为离线采样。','体块看图 01  /  眼神看实模');
 await finish('proof/03-poses',1.25)
}
async function fourth(){
 page('04','独立人形试件的 VRM 回读','Relay   /   与校服模型完全分离');
 box(58,207,745,766,'#e1e9ec',14);img('probe/front.png',1200,1200,60,214,.615,[58,207,745,766]);
 txt(91,258,'T 姿  ·  1.640 m',23,ink,600);
 txt(91,935,'角色右侧为琥珀色，左侧为薄荷色。左腕小旗的圆孔透出背景。',20,dim);
 for(const [i,k] of ['front','blink','aa'].entries()){
  let x=846+265*i;box(x,208,242,174,'#e1e9ec',9);
  img('probe/'+k+'.png',1200,1200,x+121-600*.843,293-(600-(1.337-.82)*1200/1.89)*.843,.843,[x,208,242,174]);
  txt(x+121,420,['双眼打开','仅闭右眼','元音 aa'][i],23,ink,600,'middle')
 }
 txt(850,487,'右眼与左眼高度',21,dim);num(1619,487,'63 / 63   →   7.56 / 63 mm',22,teal,'end');
 txt(850,532,'嘴部高度',21,dim);num(1619,532,'11   →   52.8 mm',22,teal,'end');
 ln(848,564,1623,564);txt(850,620,'头部侧倾后，天线末端的相对位移',24,ink,700);
 const y=v=>831-v*2.4,x=i=>911+674*i/149;
 for(let v of [60,40,20,0,-20]){ln(910,y(v),1584,y(v),v===0?muted:rule,1.35);num(895,y(v)+6,v,17,dim,'end')}
 num(875,658,'mm',16,dim,'end');
 for(let i=0;i<5;i++)num(x(i*30),912,i*.5+' s',16,dim,'middle');
 const pts=T.offsetMm.map((v,i)=>x(i)+','+y(v)).join(' ');
 svg+='<polyline points="'+pts+'" fill="none" stroke="'+teal+'" stroke-width="3.2"/>';
 circ(x(8),y(T.offsetMm[8]),5,red);txt(x(8)+22,668,'峰值 61.96 mm',19,red,600);
 txt(851,966,'两次回放轨迹一致，末段稳定在新平衡位置。',21,teal,600);
 footer('Blender 5.3.0    /    VRM 1.0    /    three-vrm 3.6.1　·　独立查看器实测 9 项通过','基础格式检查  0 错误  /  8 条扩展兼容警告');
 await finish('proof/04-vrm',1.25)
}
async function bg(){
 const scale=2048/1800,top=80*scale,H=1640*scale;
 for(let [i,id] of ['front','right','back','left'].entries()){
   start(1536,2048,field);
   const f=frame(id,768,top,H,10);
   ln(768,50,768,1999,'#858a99',1.15,'5 14');
   for(let key of ['hat_crown_apex','hat_brim_front_center','eye_line','chin','gold_chest_clasp','waist_belt_center','pink_skirt_hem','knee_center','boot_fold_cuff_top','coat_outer_tail_tips','boot_sole_ground']){
     let m=M[key],y=(1720-m.candidate_mm)*scale;
     ln(168,y,1370,y,'#6a808c',1.4,'9 12');
     num(145,y+8,m.candidate_mm,25,teal,'end');
   }
   if(i===0) arms(f,false);
   num(38,52,'S0    /    '+id.toUpperCase()+'      MM',24,ink);
   await finish('rig/'+id)
 }
 start(1536,2048,field);
 const k=2048/1080;
 ln(80,1024,1456,1024,dim,2);ln(768,145,768,1903,dim,2);
 box(768-k*312.5,1024-k*295,k*625,k*590,'#e6deda');
 for(let i=-300;i<=300;i+=50){ln(768+i*k,1024-k*295,768+i*k,1024+k*295,muted,1);if(Math.abs(i)<295)ln(768-k*312.5,1024+i*k,768+k*312.5,1024+i*k,muted,1)}
 ln(768,1024-k*295,768,1024+k*295,teal,2.5);ln(768-k*312.5,1024,768+k*312.5,1024,teal,2.5);
 gauge(768-k*312.5,768+k*312.5,385,'625 mm');txt(768,245,'+Y   /   BACK',35,dim,600,'middle');
 txt(768,1747,'−Y   /   FRONT',35,dim,600,'middle');txt(768,1830,'625 × 590 mm  仅为跨度量尺，帽檐轮廓及前后位置待定',30,ink,600,'middle');
 num(38,52,'S0    /    TOP     SPAN ONLY',24,ink);await finish('rig/top');
}
(async()=>{await first();await second();await third();await fourth();await bg()})().catch(e=>{console.error(e);process.exitCode=1});
