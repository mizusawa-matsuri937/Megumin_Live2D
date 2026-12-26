'use strict';
const $=id=>document.getElementById(id), series=['H01','H02'];
const views=[
 ['front','手背','同一只右手，两种放松姿态','看指间的浅灰背景。H01 的长指更靠拢，H02 的分离更清楚，指甲都收在指腹轮廓内。','优先看 H02。三道缝宽在同一手长位置测得，H02 的中指与无名指间距更接近原左手。'],
 ['left45','拇指侧约 45°','拇指在近侧，手背仍可见','两组均从画右侧观察右手，拇指靠近镜头。留意虎口、指甲侧缘和中指弧度。','斜侧图仅供检查自然度和遮挡。不要把它当成正侧输入。'],
 ['left','拇指侧','从拇指方向看手的厚度','拇指靠近镜头，手背在画左，指腹朝画右。长指在边缘观察时会相互遮挡。','H02 的侧腕较饱满。近侧食指在这个视角的末端高度略有偏差，重建后要单独复核。'],
 ['back','掌心','指腹与虎口','拇指在画左。手背与掌心的五个指端高度都很接近。拇指球、指垫和掌根保留柔软体积。','掌侧的虎口开口与手背仍有少许差异。浅掌纹只作表面提示，不应刻成深沟。'],
 ['right','小指侧','近处小指与远侧拇指','小指在近侧，手背在画右，指腹朝画左。拇指垫应在掌后的画左边缘露出。','侧视外轮廓通过对侧投影约束校准，内部各指的前后关系仍需在三维模型中旋转核验。'],
 ['right45','小指侧约 45°','检查手指微弯的节奏','近端小指在画左，拇指在画右远侧。手背仍可见，长指轻微弯屈，指腹朝向掌心。','两组都有部分遮挡。斜侧图用作审阅，不用于提交。']
];
const boxes=[['完整单件','0 0 1024 1536'],['指尖','185 913 654 623'],['虎口与掌面','160 566 704 678'],['腕部','228 248 568 690']];
const evidence=[
 ['review/02_H01.png','H01 四向候选'],['review/03_H02.png','H02 四向候选'],['review/04_turn.png','两组斜侧复核'],
 ['review/06_closeup.png','指甲、指腹与腕部'],['qa/baseline/03_comparison_v03.png','与 C01 等手长比较'],['review/05_C01.png','C01 原始网格机位'],
 ['review/07_profiles.png','相对视角的轮廓误差'],['../stageC2/review/01_hands.png','原手掌背与甲缘问题'],['../stageC2/interfaces/wrists.png','腕袖三维截面与接口']
];
let v=0,z=0;
function button(container,title,fn){
 const b=document.createElement('button');b.type='button';b.textContent=title;b.onclick=fn;$(container).append(b)
}
function state(id,i){Array.from($(id).children).forEach((btn,j)=>btn.setAttribute('aria-pressed',i===j))}
function select(){
 const [key,text,title,cap,note]=views[v];state('angles',v);state('zoom',z);
 const ob=series.map(k=>BOOK[k][key]);
 series.forEach((k,i)=>{
  const item=ob[i],c=$(k);
  c.querySelector('a.raw').href=item.file;c.querySelector('.txt').href=item.file.replace('.png','.txt');
  c.querySelector('.ver').textContent=text+'  ·  '+item.file.split('/').pop().slice(0,-4)+'  ·  1024 × 1536';
  const im=c.querySelector('image');im.setAttribute('href',item.file);
  c.querySelector('svg').setAttribute('viewBox',boxes[z][1]);
  c.querySelector('svg').setAttribute('aria-label',k+' '+text+' '+boxes[z][0]);
 });
 $('title').textContent=title;$('caption').textContent=cap;$('note').textContent=note;$('clay').href='qa/C01/'+key+'.png';
 const cell=x=>{let t=document.createElement('span');t.textContent=x;$('values').append(t)};
 $('values').replaceChildren();
 ['原图读数','H01','H02'].forEach(cell);
 function pair(n,a,b){[n,a,b].forEach(cell)}
 pair('物件高',...ob.map(x=>x.length+' px'));
 pair('腕部宽约',...ob.map(x=>x.min_single_span_22_47[0]+' px'));
 if(key==='front'){
  pair('指缝 (px)', '5/7/7','23/21/22');
  pair('虎口高度','63.4%','63.7%')
 }else if(key==='back'||key==='left'||key==='right'){
  const k=key==='back'?'fb':'lr';
  pair('轮廓重合',...series.map(s=>BOOK[s][k].all.toFixed(2)+'%'));
  pair('指端重合',...series.map(s=>BOOK[s][k].tips.toFixed(2)+'%'))
 }else{pair('用途','辅助检查','辅助检查')}
 $('method').textContent=key.endsWith('45')?'IMAGEGEN　/　斜侧复核':'IMAGEGEN　/　四视图候选';
}
views.forEach((i,j)=>button('angles',i[1],()=>{v=j;select()}));
boxes.forEach((i,j)=>button('zoom',i[0],()=>{z=j;select()}));
evidence.forEach(([path,title])=>{
 const a=document.createElement('a'),im=document.createElement('img'),t=document.createElement('span');
 im.src=path;im.alt=title;im.loading='lazy';a.href=path;a.className='plate';t.textContent=title;
 a.append(im,t);$('gallery').append(a)
});
document.addEventListener('keydown',e=>{
 if(e.ctrlKey||e.altKey||e.metaKey)return;
 if(e.key==='ArrowRight'||e.key==='ArrowLeft'){v=(v+(e.key==='ArrowRight'?1:5))%6;e.preventDefault();select()}
 if(/^[1234]$/.test(e.key)){z=Number(e.key)-1;select()}
});
$('pairs').textContent=series.map(k=>k+' 的手背与掌心轮廓重合度为 '+BOOK[k].fb.all.toFixed(2)+'%，两侧为 '+BOOK[k].lr.all.toFixed(2)+'%。').join('')+'对向图使用了共同的轮廓量尺。数值只描述前臂居中、等物件长后的二维外形。虎口高度按中指尖到腕参考线的手长归一，三道指缝单位为像素。';
select();

