'use strict';
const items=[
['nailL','左指尖','指甲伸出了指腹','左手掌侧 · 斜视','白模和线框都能看见狭长的甲缘。八根长指沿各自纵切面量取，距末端 0.002 BU 处的厚度只有 0.008 BU 处的 22%–29%。','先把指腹做圆，再按甲床收短甲缘。掌面应以指腹构成自然的末端轮廓。','hands/tips.png','wire'],
['nailR','右指尖','甲缘局部出现小折角','右手手背 · 斜视','原网格已能表现甲片。食指和无名指端部仍显平切或细碎，涂色无法改变轮廓。','验收白模的侧面和掌侧，再确定甲面颜色与反光。','review/01_hands.png','wire'],
['handR','右手背','右手指缝最需要调整','右手 · 手背','距中指尖 0.034 BU，中指与无名指间宽约 0.000668 BU，仅为左侧的 40%。右手掌宽仍与左侧相近。','保留手掌尺寸，校准指宽、指缝及指根深度，同时保留微屈。','hands/webs.png','d02light'],
['handL','左手背','保留较自然的指距','左手 · 手背','同一位置的指距约 0.001691 BU。掌背弧高与右侧相近，手套边缘仍有不规则过渡。','把左手的间距作为造型参照。另一侧只镜像手部，再按各自腕轴修整。','hands/webs.png','d02light'],
['palmR','右掌','手套下面缺少独立掌面','右手 · 掌面','沿手掌中段发出的 112 条前后射线都只穿过前后两个表面。五指与深色手套连通。','先做完整手掌、掌根和指蹼，再给蓝紫灰手套做真实的内壁和包边。','hands/cuffs.png'],
['palmL','左掌','轻微弯曲与拇指根部','左手 · 掌面','离中指尖 0.052 BU 的截面上，拇指与手掌间隙约 0.00691 BU。掌根被手套覆盖，无法由外表面还原真实皮肤。','保留虎口空间。握拳与持杖前，复核拇指对掌、手套压褶与指腹接触。','hands/tips.png'],
['cuffR','袖口','袖口确有深度，向内却封闭','右袖 · 袖内观察','腕口上方 0.020 BU 处，手套至袖内壁的最窄间距为右 0.01604、左 0.01163 BU。继续向内至 0.046 BU 均仅有一个外轮廓。','袖内壁和前臂分别补通。镜像腕部后，左右定位中心仍相差约 0.00183 BU。','interfaces/wrists.png'],
['neck','颈口','留出上颈接合余量','领口 · 右前上方','上颈截面宽 0.04012 BU，前后深 0.04469 BU。顶面为倾斜封口，肩部与领根遮住了内部结构。','保留肩宽和颈高。后续在独立身体副本上处理领座，再检查颈后和下颌活动空间。','interfaces/zones.png','d02light'],
['chest','披肩','胸扣几乎和布料一样哑','胸前 · 正面近景','圆扣中心金属度约 0.004，披肩约 0.008。编绳和短垂带有立体起伏，领带中线后缺少独立背面。','保留大褶，分出编绳、圆扣、斜纹领带和两条垂带。重做前后层次。','geometry/layers.png','d02light'],
['buckle','腰扣','扣针与带身连在一起','腰部 · 斜前方','银扣金属度已经达到 0.988。扣针有外形，针与带身没有可靠的独立配合。领带末端最后一道色界也被截平。','单独重建带身、框、针和扣眼。末道斜纹应延续到领带尖。','costume/sections.png'],
['hem','裙摆','右前 45° 露出浅缝','短摆 · 右前 45°','原始 860 × 1520 渲染第 678 行有 12 个像素穿过两段棕边间隙，首先打在后方肤色面。正面同高度仍有搭接。','延长内折或加连续内衬，保留宽折和分段棕边。两个斜面与正侧面都需复核。','geometry/hem.png'],
['bow','靴口','保留翻边，重做扁带与内靴','右靴 · 局部','V 口与系绳有实际几何。带环偏圆，靴口的局部空隙向下就封闭，靴筒未见完整内壁。','重建有厚度的翻边、扁带、内靴及足部。鞋型和靴筒高度保持原样。','legs/charts.png'],
['boots','腿靴','鞋底需要重新找平','正面偏右 · 双腿','人物右侧缠带、左侧深色袜方向正确。46,697 个鞋底有效样本中，接近最低水平面的点集中在鞋跟内缘。前掌中央距地中位数为 0.00263 BU。','保留腿长、膝位、脚背和足弓，分别确定前掌与鞋跟支撑区。','legs/charts.png','d02light'],
['front','全身','已认可的整体比例保持锁定','C01 · 正面','原始 4,984,276 个三角面。跨 UV 接缝按位置还原后，有效面组成一个主体和一个仅 10 面的微壳。','大轮廓是后续制作的定位依据。可换装的衣物、素体和运动关节仍需分层。','geometry/crossings.png','d02light']
];
const plates=[
['review/01_hands','01　两手、白模与原三角面'],['hands/tips','02　八根长指的真实纵切'],['hands/webs','03　中指与无名指的间隙'],
['review/04_wrist','04　腕部偏转干涉试验'],['geometry/sleeves','05　袖腔纵向封合'],['interfaces/wrists','06　双腕定位与余量'],
['review/02_costume','07　衣饰交界标注'],['costume/sections','08　短摆与衣物层数'],['geometry/hem','09　右前 45° 遮挡射线'],
['geometry/layers','10　全身六处横截面'],['legs/charts','11　长靴内壁与接地'],['geometry/crossings','12　两处微小网格自交'],
['review/03_skin','13　皮肤底色与灯光对照'],['interfaces/sweep','14　宽袖收拢试验'],['interfaces/zones','15　颈部与各关节截面']
];
const $=id=>document.getElementById(id);
const show=(v)=>{$('r').value=v;$('clip').style.clipPath='inset(0 '+(100-v)+'% 0 0)';$('slicer').style.left=v+'%';$('slicer').hidden=v==0||v==100;$('lt').hidden=v<15;$('rt').hidden=v>85};
const button=(parent,label,fn)=>{const el=document.createElement('button');el.type='button';el.textContent=label;el.onclick=fn;$(parent).appendChild(el);return el};
let idx=0;
const switchMode=(m)=>{
 const k=items[idx][0], right='render/'+k+'_'+m+'.png';
 $('under').src=right;$('rt').textContent={wire:'线框',d02light:'D02 灯光',clay:'白模'}[m];
 $('under').alt=items[idx][1]+' · '+$('rt').textContent;
 for(const b of $('modes').children)b.setAttribute('aria-pressed',b.dataset.m===m);
 show(50)
};
function pick(i){
 idx=i;
 const [k,title,name,note,facts,finding,probe,alt]=items[i];
 $('name').textContent=name;$('indicator').textContent=note+'　/　C01';$('facts').textContent=facts;$('finding').textContent=finding;
 const url=['nailL','nailR','cuffR','neck','buckle','hem','bow'].includes(k)?'render/'+k+'_pbr.png':'../stageC/review/C01/'+k+'.png';
 $('above').src=url;$('above').alt=title+' · 原材质';$('orig').href=url;$('probe').href=probe;
 $('probe').textContent=probe.includes('review')?'查看标注 ↗':'查看证据 ↗';
 for(const [j,b] of [...$('parts').children].entries())b.setAttribute('aria-pressed',i===j);
 $('modes').replaceChildren();
 for(const m of ['clay',alt].filter(Boolean))button('modes',{wire:'与线框对比',d02light:'与 D02 灯光对比',clay:'与白模对比'}[m],()=>switchMode(m)).dataset.m=m;
 switchMode('clay')
}
items.forEach((it,i)=>button('parts',it[1],()=>pick(i)));
for(const [src,t] of plates){let a=document.createElement('a'),img=document.createElement('img'),l=document.createElement('span');a.className='plate';a.href=src+'.png';img.src=a.href;img.alt=t;img.loading='lazy';l.textContent=t;a.append(img,l);$('gallery').appendChild(a)}
$('r').oninput=()=>show(+$('r').value);
document.addEventListener('keydown',e=>{if(e.ctrlKey||e.metaKey||e.altKey)return;const n={'0':0,'1':100,'5':50}[e.key];if(n!==undefined)show(n)});
pick(0);

