from pathlib import Path
import json,hashlib,shutil,subprocess
D=Path(__file__).resolve().parents[1]
E=D.parent;A=D/'art';A.mkdir(exist_ok=True)
read=lambda f:json.loads(f.read_text())
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
model=read(D/'records/model.json')
source=read(E/'records/tripo-model.json')
imgs={}
for f in [E/'records/frames.jsonl',D/'records/frames.jsonl']:
 for line in f.read_text().splitlines():
  r=json.loads(line)
  if r['source_sha256'] not in [source['sha256'],model['sha256']]:continue
  path=f.parents[1]/r['path']
  if path.exists():imgs[path.resolve()]=r
def frame(name,label,variant):
 path=(D/name).resolve();r=imgs[path];assert sha(path)==r['sha256']
 k=r['cam'];angle={'front':0,'l45':45,'r45':-45,'l90':90,'r90':-90,'back':180}[k]
 cam=r['matrix'];p=sha(path)[:12]+'.png'
 if not (A/p).exists():subprocess.run(['sips','--resampleHeight','220',str(path),'--out',str(A/p)],check=True,stdout=subprocess.DEVNULL)
 ident=hashlib.sha256(json.dumps([cam,r['ortho'],r['wh']]).encode()).hexdigest()[:15]
 return dict(src=name,thumb='art/'+p,label=label,variant=variant,mode='material',step='target',angle=angle,pair=ident,source='Cycles / Metal · '+str(r['samples'])+' samples · '+str(r['frame'])+' 帧')
items=[]
def add(key,title,group,note,frames,pair=False):
 if pair:assert len(frames)==2 and frames[0]['pair']==frames[1]['pair']
 items.append(dict(id=key,title=title,group=group,note=note,frames=frames,defaultIndex=0,defaultView='pair' if pair else 'single'))
for id,title,tag,angle,group,note in [
 ('J01','下颌到颈前','jaw','r45','neck','沿下颌底实测曲面向外翻转颈部上缘。查看颏下接缝和侧面投影。'),
 ('J02','颈根与肩线','chest','front','neck','中段收束，向领口随肩线展开。检查发束与锁骨区。'),
 ('J03','耳后与肩颈','side','l90','neck','看后颈是否自然延续到肩部，以及耳朵相对于肩线的位置。'),
 ('H01','左腕与五指','hand','l90','arms','旧版的旋转集中在腕心。R2 将旋转分给前臂，保留掌根和各指的独立弯曲。'),
 ('H02','右腕与掌心','hand','r90','arms','同一时刻的后摆手。检查腕口宽度、掌背和指节。')]:
 add(id,title,group,note,[frame(f'review/{tag}_{i}_{angle}.png',title,var)for i,var in [(5,'R2'),(10,'原 T09')]],True)
def caption(k):return dict(front='正面',l45='左前',r45='右前',l90='左侧',r90='右侧',back='背面')[k]
for k,id in [('l90','W07'),('front','W08'),('r45','W09'),('l45','W10'),('back','W11')]:
 add(id,'迈步 · '+caption(k),'poses','取同一 Tripo 步相和机位。R2 将颈前线向下颌延展，分散腕部扭转，让前跟和后掌同时接地。按 S 滑动比较。',[frame(f'review/walk_5_{k}.png',caption(k),'R2'),frame(f'../review/T09/shoe_{k}.png',caption(k),'原 T09')],True)
add('V01','整身环视','poses','在六个实渲角度之间切换。',[frame('review/walk_5_'+k+'.png',caption(k),'R2') for k in ['l90','l45','front','r45','r90','back']])
add('S01','自然站立','poses','Tripo standing_relax 第 48 帧重定向。',[frame('review/stand_2_'+k+'.png',caption(k),'R2')for k in ('front','l90')])
add('G01','不同步相','poses','鞋底高度逐姿调整，属于离散试件。',[frame(f'review/{tag}_{i}_l90.png',caption('l90'),name)for tag,i,name in [('other',3,'移重'),('walk',5,'接地'),('other',7,'经过')]])
add('G02','另一侧迈步','poses','Tripo walk 第 22 帧。',[frame('review/other_9_r45.png','右前','R2')])
for k,id in [('l90','P01'),('front','P02')]:
 add(id,'头身比例 · '+caption(k),'compare','三个版本共用修订步态。百分比表示相对原头部的等比尺寸。原始中性姿态保留在 1 和 12 帧。',[frame(f'review/{tag}_{i}_{k}.png',caption(k),lab)for tag,i,lab in [('walk',5,'91.8%'),('size',11,'95.5%'),('size',10,'100%')]])
add('N01','颈部横截面','neck','此图为颈部中段独立修订的网格截面。下颌上端另见几何质检。',[dict(src='team/neck/profile.svg',label='平面切片',mode='section',variant='中段',pair='section')])
add('N02','颏下弧线','neck','按实际模型切面观察原来的转角和本次延展后的弧线。',[dict(src='team/jaw/section.svg',label='颏下切面',mode='section',variant='I',pair='section2')])
for file in ['review.css','viewer-emblem.svg','review.js','gallery.js']:
 shutil.copyfile(E/'art'/file,A/file)
js=(A/'review.js').read_text().replace('const name = G.groups[key]?.[0]',"if(!batch.length)continue;const name = G.groups[key]?.[0]")
(A/'review.js').write_text(js)
g=A/'gallery.js'
g.write_text(g.read_text().replace("compare: ['修正对照', '候选与修正记录']", "compare: ['头身比例', '三档比例对照']").replace("neck: ['头颈与肩', '头颈与肩关节']", "neck: ['下颌与肩颈', '下颌与肩颈']").replace("target:'目标'","target:'实测'"))
(D/'index.html').write_text((E/'index.html').read_text().replace('Tripo 绑定试验 · 未通过','R2 · 头颈、腕部与步态').replace('Megumin_BaseBody_E03_Tripo.blend',model['file']).replace('1 H = 0.205 BU','原头高 0.205 BU'))
(A/'data.js').write_text('window.E03='+json.dumps(dict(model='model/'+model['file'],home='W07',items=items,qa='qa/results.json',report='report.html'),ensure_ascii=False)+';\n')
print('items',len(items),'frames',sum(len(r['frames'])for r in items))
