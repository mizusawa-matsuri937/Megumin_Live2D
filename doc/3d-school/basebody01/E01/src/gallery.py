"""Build an offline index. Source PNGs are read-only, thumbnails have independent filenames."""
from pathlib import Path
import json,sys,hashlib
from PIL import Image
E=Path(__file__).resolve().parents[1]
PARTIAL='--partial' in sys.argv
shots=json.loads((E/'records/shots.json').read_text());model=json.loads((E/'records/model.json').read_text())
def review(key,mode='color',a03=False):return ('../../assembly03/'if a03 else '')+f'review/{mode}/{key}.png'
ready={r['path'] for r in map(json.loads,(E/'records/render.jsonl').read_text().splitlines())if r['model_sha256']==model['sha256']}
def checkurl(url):
 return (E/url).is_file() and (not url.startswith('review/') or url in ready)
ruler=dict(centerZ=.578,spanZ=1.227,soleZ=.018)
gallery=[]
J=json.loads((E/'records/joints.json').read_text())['joints']
paths=[['head','upper_neck','neck','thorax','chest','waist','spine','pelvis']]
for side in ('L','R'):
 paths.extend([['neck']+[f'{k}.{side}' for k in ('clavicle','shoulder','elbow','wrist','palm','middle.mcp','middle.tip')],['pelvis']+[f'{k}.{side}' for k in ('hip','knee','ankle','toe','toe1.tip')]])
def projection(spec):
 def dot(j,k):return sum((j[i]-spec['m'][i][3])*spec['m'][i][k] for i in range(3))
 return {key:[round(.5+dot(J[key]['xyz'],0)*spec['h']/spec['w']/spec['scale'],7),round(.5-dot(J[key]['xyz'],1)/spec['scale'],7)]for key in sorted(set(sum(paths,[])))}

def emit(id,group,title,caption,color,clay=None,compare=None,compareClay=None,**kwargs):
 if PARTIAL and (not checkurl(color) or (compare and not checkurl(compare))):return
 assert checkurl(color),color
 r=dict(id=id,group=group,title=title,caption=caption,color=color,**kwargs)
 base=shots.get(id.removeprefix('support_'))
 if base and base['w']==1440 and base['h']==2560:r['points']=projection(base)
 if clay and (not PARTIAL or checkurl(clay)):r['clay']=clay
 if compare:r['compare']=compare
 if compareClay and ('clay'in r) and (not PARTIAL or checkurl(compareClay)):r['compareClay']=compareClay
 for k in ('compare','clay','compareClay'):
  if k in r:assert checkurl(r[k]),r[k]
 f=E/color;dest=E/f'art/thumb/{id}.jpg'
 dest.parent.mkdir(exist_ok=True,parents=True)
 if not dest.exists() or dest.stat().st_mtime_ns<f.stat().st_mtime_ns:
  with Image.open(f) as p:
   p.thumbnail((280,320),Image.Resampling.LANCZOS)
   p.convert('RGB').save(dest,quality=91,subsampling=0)
 r['thumb']=str(dest.relative_to(E));gallery.append(r)
titles={'waist':'腰线与裤脚','legs':'腿长与独立足底','boots':'校靴与足弓','upper':'锁骨与肩线','knees':'膝轴与小腿','neckL':'左颈与肩坡','neckR':'右颈与肩坡'}
for key,s in shots.items():
 if PARTIAL and key in ["wire_full","wire_neck"]:continue
 group=s['group'];ref=s['ref'];tag=s['state']
 opts={'mainTitle':'E01 · K'}
 c=review(key);w=review(key,'clay') if tag!='wire' else None
 a=review(ref,a03=True) if ref else None;aw=review(ref,'clay',True) if ref else None
 if 'angle' in s:opts.update(angle=s['angle'])
 if group=='候选':
  a,aw=c,w;c,w=review(ref),review(ref,'clay');opts.update(compareTitle='S · 纤细',mainTitle='K · 推荐',defaultMode='pair')
  if ref!='half_front':opts['ruler']=ruler
 if group=='比例':
  opts['defaultMode']='pair'
  if key.startswith('flat_'):opts.update(ruler=ruler,mainTitle='K · 独立足底')
 if tag=='wire':opts.update(colorLabel='控制线',mainTitle='K')
 if key=='wire_full':opts.update(ruler=ruler)
 if key in ['rod','half','glove','cuffL','open']:
  t={'rod':'bare_rod','half':'bare_half','glove':'handL','cuffL':None,'open':None}[key]
  if t:
   a,aw=review(t),review(t,'clay');opts.update(compareTitle='H02-S',mainTitle='H02-S + G02')
 emit(key,group,titles.get(key,s['title']),s['caption'],c,w,a,aw,**opts)
for key in ['front','l45','l90','back']:
 emit('support_'+key,'比例','穿鞋前后 · '+shots[key]['title'],'主选 K 同一副身体和同一相机。左边独立足底，右边仅增加可拆低帮鞋和短袜筒。对照肩线、腿形与画面下方的视觉重量。',review(key),review(key,'clay'),review('flat_'+key),review('flat_'+key,'clay'),mainTitle='K · 穿鞋',compareTitle='K · 独立足底',ruler=ruler,defaultMode='pair')
diagrams=[
 ('points','关节与体积形心','rig/landmarks','K 身体控制层的均匀体积形心投影落在支撑多边形内。未赋予头部、手部和衣物真实质量。'),
 ('neck_section','上颈与颈根','neck/sections','A03 上颈 21,040 点原位保留。下接合环长度约 0.1516 BU。'),
 ('hair_support','双鬓支撑','hair/support-preview','运动上衣和校服需要不同的发束平衡。图中为真实截线，两个方案都保留 81 个原导向点。'),
 ('shoe_section','足弓与校靴','feet/support','靴外形、平底与 6° 试摆按同一坐标展示。鞋垫与抬跟角仍属假设。'),
 ('arms','双腕接续截面','wrist/section','左腕保守净距更小，优先在左侧验证袖腔。'),
 ('opening','袖腔与手背开口','wrist/fit','左袖口与新前臂的三维最小净距为 0.008117 BU。'),
 ('twist','腕部扭转与屈伸','wrist/motion','六个附加静态样本。旋转分摊至前臂，手腕与手套不重新镜像。'),
 ('grip','圆杆与掌指剖面','hand/grip','截面检查保留正间隙。没有施力、杆件摩擦或防滑验证。'),
 ('digits','手势与持杖轴','rig/hand','左手三组静态手势均在同一拓扑上生成，骨点为后续试弯基准。'),
 ('coverage','可逆衣层与开口','rig/coverage','用两件真实运动衣片核查可逆遮挡位置。所有正式渲染完整保留身体。')]
for key,title,f,desc in diagrams:
 emit(key,'实测',title,desc,'research/'+f+'.png',mainTitle='E01',colorLabel='测量图')
for k,label in [('front','正面'),('l90','左侧'),('back','背面')]:
 emit('objects_'+k,'实测','可见分件 · '+label,'真机位的 Cycles 物体分色。青绿为新身体，金色为 H02-S，上颈为橙色，棕色为 A03 头部。白色短袖与紫色短裤覆盖在完整身体上。', 'qa/objects_'+k+'.png',compare=review(k),mainTitle='K',compareTitle='正式材质',colorLabel='分件',defaultMode='pair',ruler=ruler)
for key,name,label in [('front','fullbody_front','全身原画'),('half_front','halfbody_front','半身原画'),('legs','legs_boots_highres','腿部与校靴'),('half_l90','face_hat_closeup','脸与发型')]:
 emit('official_'+key,'原画',label,'项目官方 Live2D 原图与 E01 原始渲染。原画姿势、帽子和服装不同，各自适应窗口，不能用逐像素滑动判断。',review(key),review(key,'clay'),'../../../../Megumin_3D_Reference/00_live2d_originals/live2d_'+name+'.png',mainTitle='E01 · K',compareTitle='官方 Live2D',defaultMode='pair',aligned=False)
assert len({s['id'] for s in gallery})==len(gallery)
out=dict(shots=gallery,ruler=ruler,chains=paths,ready=len(ready),total=sum(1+(s['state']!='wire') for s in shots.values()))
(E/'records/gallery.js').write_text('window.E01='+json.dumps(out,ensure_ascii=False,indent=1)+';\n')
print(len(gallery),'views',out['ready'],'/',out['total'])
