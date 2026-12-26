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
 for k in ('compare','clay','compareClay','compareAlt','compareAltClay'):
  if k in r:assert checkurl(r[k]),r[k]
 f=E/color;dest=E/f'art/thumb/{id}.jpg'
 dest.parent.mkdir(exist_ok=True,parents=True)
 if not dest.exists() or dest.stat().st_mtime_ns<f.stat().st_mtime_ns:
  with Image.open(f) as p:
   p.thumbnail((280,320),Image.Resampling.LANCZOS)
   thumb=p.convert('RGB')
   if 'A' in p.getbands():
    thumb=Image.new('RGB',p.size,(222,226,234));thumb.paste(p,mask=p.getchannel('A'))
   thumb.save(dest,quality=91,subsampling=0)
 r['thumb']=str(dest.relative_to(E));gallery.append(r)
A03={i['id']:i for i in json.loads((E/'../../assembly03/records/shots.json').read_text())}
old=json.loads((E/'../E01/records/shots.json').read_text())
check=[]
def match(key,x,y,dest):
 assert x['m']==y['m'] and x['scale']==y['scale'] and x['w']*y['h']==x['h']*y['w'],(key,dest)
 check.append(dict(key=key,reference=dest,same_camera=True,scale=x['scale'],aspect=x['w']/x['h'],same_dimensions=x['w']==y['w']))
for k,s in shots.items():
 group=s['group'];ref=s['ref'];tag=s['state'];tech=tag in ('atlas','guard')
 opts={'mainTitle':'E02'}
 if 'angle' in s:opts['angle']=s['angle']
 if k.startswith('flat_'):opts.update(ruler=ruler,mainTitle='E02 · 独立足底')
 c=review(k);w=None if tech else review(k,'clay');a=aw=None
 if s['match']:
  q=s['match'];match(k,s,old[q],'E01/'+q);a='../E01/'+review(q);aw='../E01/'+review(q,'clay')
  opts.update(compareTitle='E01 · K')
 if not tech and s['match'] and ref:
  match(k,s,A03[ref],'A03/'+ref)
  opts.update(compareAlt=review(ref,a03=True),compareAltClay=review(ref,'clay',True),compareAltTitle='A03 · 校服')
 if tech:
  if k=='uv_wrist':s['caption']='原手、腕带和前臂分属于不同 UV 岛。这里方格有错位和疏密变化，几何共边与物理接合另由左腕剖面复核。'
  if k=='uv_handL':s['caption']='手部 v2，保留原来的 62 岛。指尖与手背在展开边界处出现格线错位。查看正式材质可核对原贴图。'
  if k=='uv_ankle':s['caption']='足背、足底和独立趾岛各有展开缝。趾腹改用 T 形短缝，足底仍有局部拉伸。'
  q=k.split('_',1)[1]
  q='flat_'+q if 'flat_'+q in shots else q
  match(k,s,shots[q],'E02/'+q)
  a=review(q);opts.update(colorLabel='UV 棋盘' if tag=='atlas' else '区域',compareTitle='E02 · 运动服')
  if s['w']==1440:opts['ruler']=ruler
 if k=='gloveR':
  a=review('handR');aw=review('handR','clay');opts.update(compareTitle='E02 · 右手')
  match(k,s,shots['handR'],'E02/handR')
 emit(k,group,s['title'],s['caption'],c,w,a,aw,**opts)
for k in ['front','l45','l90','r90','back']:
 match('support_'+k,shots[k],shots['flat_'+k],'E02/flat_'+k)
 emit('support_'+k,'比例对照','穿鞋前后 · '+shots[k]['title'],'左图独立足底，右图低帮运动鞋与短袜。两组骨点完全一致，独立足底 Z=0.018，着鞋外底 Z=0。',review(k),review(k,'clay'),review('flat_'+k),review('flat_'+k,'clay'),mainTitle='E02 · 穿鞋',compareTitle='E02 · 独立足底',ruler=ruler,defaultMode='pair')
for k,g,title,f,desc in [
 ('neck_section','连续接缝','上颈与颈根 · 剖面','neck/sections','新旧封口与整圈接带的实测剖面。上颈保留原 21,040 个点，接带新增八环。'),
 ('arm_section','连续接缝','双腕 · 纵剖与布线','wrist/continuous','旧接续区为两个独立闭合件。新表面删除内部封口，从 96 点过渡至 1,121 点。'),
 ('atlas','布线与 UV','E02 Atlas · 整体','atlas','新 UV 草案在同一单位方形内分区。手部仍有少量高拉伸区域，正式烘焙应复核最小岛间距。'),
 ('atlas_body','布线与 UV','身体 · 趾端展开','uv/overview','保留 20 个身体岛。脚趾独立展开，趾腹采用 T 形短缝。'),
 ('atlas_hand','布线与 UV','双手 · 两版展开比较','hand/overview','每只手保留 62 岛，展示同一面在初版与 v2 的方向伸缩。原贴图单独留在 UVMap。'),
 ('opening','遮挡','25 个开口与遮挡切换','coverage/coverage','深色区域为通过开口测试的内部候选。短袜两端可见，单独的袜筒不遮挡小腿。'),
 ('palette','色板','肌肤 · 五组节点输入','palette','对照上颈、躯干与双手着色节点。颜色来自 Blender 线性 RGB，未加入场景光照与接触阴影。')]:
 emit(k,g,title,desc,'research/'+f+'.png',colorLabel='实测')
for k,title in [('flat_front','全身四边面'),('upper','肩颈与锁骨'),('neckL','上颈接带'),('wrist','左腕接带'),('elbow','肘部'),('knees','双膝与小腿'),('ankle','脚踝与足趾')]:
 opts={'colorLabel':'布线','compareTitle':'E02 · 运动服'}
 if k=='flat_front':opts['ruler']=ruler
 emit('wire_'+k,'布线与 UV','布线 · '+title,'蓝灰线显示母体保留的细分四边面，暖色线显示新增颈腕三角接带。极密的原手与颈上段用灰模显示。短袖和短裤为母体分区着色。','qa/wire_'+k+'.png',compare=review(k),**opts)
for k in ['front','l90','back']:
 emit('objects_'+k,'实测','物体分色 · '+shots[k]['title'],'重开工程的 Cycles 物体分色。深梅色为独立头部，青绿为整个身体，练习衫、短裤和鞋袜单独着色。左图显示 E01 分件状态，旧手为黄色，旧颈为橙色。','qa/objects_'+k+'.png',compare='../E01/qa/objects_'+k+'.png',mainTitle='E02 · 连续',compareTitle='E01 · 分件',defaultMode='pair',ruler=ruler,colorLabel='物体')
for k,label in [('front','全身'),('half_front','上半身'),('legs','腿与靴'),('half_l90','脸与发型')]:
 name={'front':'fullbody_front','half_front':'halfbody_front','legs':'legs_boots_highres','half_l90':'face_hat_closeup'}[k]
 emit('official_'+k,'原画',label+' · 官方原画','官方原画与 E02 的投影、姿态和穿着不同。按各自画幅并排观察。',review(k),review(k,'clay'),'../../../../Megumin_3D_Reference/00_live2d_originals/live2d_'+name+'.png',mainTitle='E02',compareTitle='官方 Live2D',defaultMode='pair',aligned=False)
assert len(gallery)==len(set(r['id']for r in gallery))
order=['全身','比例对照','连续接缝','手足','布线与 UV','遮挡','色板','实测','原画']
gallery.sort(key=lambda r:(order.index(r['group']),0 if r['id'] in ['atlas','opening']else 1))
total=sum(1+(x['state']not in ('atlas','guard'))for x in shots.values())
allurls=sorted({v for x in gallery for k,v in x.items() if k in ('color','clay','compare','compareClay','compareAlt','compareAltClay','thumb')})
out=dict(shots=gallery,ruler=ruler,chains=paths,ready=len(ready),total=total)
if not PARTIAL:
 assert len(ready)==total and all(checkurl(u)for u in allurls)
 (E/'qa/registered.json').write_text(json.dumps({'matched':len(check),'matches':check},indent=1))
(E/'records/gallery.js').write_text('window.E02='+json.dumps(out,ensure_ascii=False,indent=1)+';\n')
print('Gallery',len(gallery),'views',len(allurls),'files',len(ready),'/',total)
