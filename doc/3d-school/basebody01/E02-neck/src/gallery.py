"""Rebuild the E02 main body book from registered renders and frozen reference cameras."""
import json,hashlib,re,sys,shutil
from pathlib import Path
from PIL import Image
import numpy as np
P=Path(__file__).resolve().parents[1]
B=P.parent;I=B/'E02-integrated';R=B/'E02-F01/continuation'
def read(p):return json.loads(p.read_text())
def write(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=1,allow_nan=False)+'\n')
E=B/'E02';K=B/'E01';A=B.parent/'assembly03'
partial='--preview' in sys.argv
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def history(root,n):
 return {a['path']:a for a in map(json.loads,(root/n).read_text().splitlines())}
old=read(E/'records/shots.json');keys=list(old)[:26]
kc=read(K/'records/shots.json');ac={x['id']:x for x in read(A/'records/shots.json')}
ledger=history(P,'records/frames.jsonl')
external={x:history(x,'records/render.jsonl') for x in [E,K,A]}
digest=read(P/'records/model.json')['sha256']
sources=read(R/'qa/after.json')
parents={K:sources['../E01/model/Megumin_BaseBody_E01.blend']['sha256'],E:sources['../E02/model/Megumin_BaseBody_E02.blend']['sha256'],A:sources['../../assembly03/model/Megumin_School_A03.blend']['sha256']}
def match(s,matrix,scale,w,h):
 assert abs(np.array(s['m'])-matrix).max()<1.e-6 and abs(s['scale']-scale)<1e-6
 assert s['w']*h==s['h']*w
files={};registered=[]
previous=history(I,'records/frames.jsonl')
base=read(I/'records/model.json')['sha256']
reuse={'legs','ankle','arch','court','knees','knee_side','wrist','wristR'}
def local(mode,k,clay=False):
 p='review/'+('clay_' if clay else '')+mode+'/'+k+'.png'
 if k in reuse:
  t=previous[p];assert t['source_sha256']==base and t['engine']=='CYCLES'
  match(old[k],np.asarray(t['matrix']),t['scale'],t['w'],t['h'])
  path='../E02-integrated/'+p
  files[path]=t['sha256'];registered.append(dict(reference=path,camera=k))
  return path
 if p not in ledger:
  if partial or clay and k in keys and k not in ('front','l45','r45','l90','r90','l120','r120','l135','r135','back'):return None
  raise ValueError(p)
 t=ledger[p]
 assert t['source_sha256']==(base if mode=='before' else digest) and t['engine']=='CYCLES' and t['device']=='GPU'
 if mode in ['before','after']:
  assert t['camera']=='E02 N01 / '+k
  other=ledger[p.replace('after','before')]
  for field in ('scale','matrix','samples','w','h','adaptive_min','threshold','mode'):
   assert t[field]==other[field],(k,field)
  assert np.max(abs(np.array(t['matrix'])[:3,:3]-np.array(old[k]['m'])[:3,:3]))<1.e-6
  files[p]=t['sha256']
  return p
 assert t['mode']==('01 · 标准身体 · 赤足' if mode=='bare' else '02 · 标准身体 · 鞋袜')
 assert t['camera']=='E02 / '+k
 match(old[k],np.asarray(t['matrix']),t['scale'],t['w'],t['h'])
 files[p]=t['sha256']
 return p
def ref(root,k,base,clay=False):
 spec={E:old,K:kc,A:ac}[root][k]
 match(old[base],np.asarray(spec['m']),spec['scale'],spec['w'],spec['h'])
 path='review/'+('clay' if clay else 'color')+'/'+k+'.png'
 t=external[root][path]
 assert t['model_sha256']==parents[root]
 assert t.get('engine','CYCLES')=='CYCLES'
 assert t['w']==spec['w'] and t['h']==spec['h']
 name={E:'../E02/',K:'../E01/',A:'../../assembly03/'}[root]+path
 files[name]=t['sha256'];registered.append(dict(reference=name,camera=base))
 return name
J=read(P/'records/joints.json')['joints']
chains=[['head','upper_neck','neck','thorax','chest','waist','spine','pelvis']]
for side in ('L','R'):
 chains.extend([['neck']+[f'{k}.{side}' for k in ('clavicle','shoulder','elbow','wrist','palm','middle.mcp','middle.tip')],['pelvis']+[f'{k}.{side}' for k in ('hip','knee','ankle','toe','toe1.tip')]])
chains.extend([['ankle.'+side,'heel.'+side,'ball.'+side,'toe1.tip.'+side]for side in 'LR'])
def points(spec):
 def dot(j,k):return sum((j[i]-spec['m'][i][3])*spec['m'][i][k] for i in range(3))
 return {k:[round(.5+dot(J[k]['xyz'],0)*spec['h']/spec['w']/spec['scale'],7),round(.5-dot(J[k]['xyz'],1)/spec['scale'],7)]for k in sorted(set(sum(chains,[])))}
items=[]
def emit(group,prefix,k,state,baseline,name,caption,alt=None,single=False,title=None):
 color=local(state,k)
 if not color:return
 white=local(state,k,True)
 def lookup(base,c=False):
  return local(base,k,c) if isinstance(base,str) else ref(base[0],base[1],k,c)
 other=lookup(baseline)
 if not other:return
 key=prefix+k
 s={'id':key,'title':title or old[k]['title'],'camera':k,'group':group,'color':color,'mainTitle':'N01 · '+('赤足' if state=='bare' else '鞋袜'),
    'caption':caption,'compare':other,'compareTitle':name,'defaultMode':'single' if single else 'pair','colorLabel':'材质'}
 if white:
  other_white=lookup(baseline,True)
  if other_white:s.update(clay=white,compareClay=other_white)
 if alt:
  s.update(compareAlt=lookup(alt),compareAltTitle='A03 · 校服')
  if white:s['compareAltClay']=lookup(alt,True)
 if prefix=='neck_':
  s.update(ruler=False,angle=old[k]['angle'],mainTitle='修复后 · N01')
 elif k in reuse:
  s['mainTitle']='沿用 · 整合版'
  s['caption']+=' 该视野不含本次修形区域，沿用整合版原始渲染。'
 elif k in keys:
  s['points']=points(old[k])
  if 'angle' in old[k]:s['angle']=old[k]['angle']
  else:s['elevation']=True
  if prefix=='prev_':s.update(spin=False,ruler=dict(centerZ=.578,spanZ=1.227,soleZ=.018))
 target=P/'art/thumb'/Path(color).parent.name/(k+'.jpg')
 target.parent.mkdir(parents=True,exist_ok=True)
 if not target.exists() or target.stat().st_mtime_ns<(P/color).stat().st_mtime_ns:
  with Image.open(P/color)as image:
   image.thumbnail((280,320),Image.Resampling.LANCZOS);image.save(target,quality=91,subsampling=0)
 s['thumb']=str(target.relative_to(P))
 items.append(s)
for k in ['r120','r135','back','l135','l120','l90','r90','r105']:
 title={'r120':'右后 120° · 截图处','r135':'右后 135°','l120':'左后 120°','l135':'左后 135°','r105':'右后 105°','l90':'左侧 90°','r90':'右侧 90°','back':'正背面'}[k]
 desc={'r120':'看每张图左侧，发尾和红色领口之间。原来的凸起和下方凹痕已顺成一条弧线。按 S 拖动分界，M 核对白模。','back':'观察颈根两侧是否均匀过渡到肩线。左右发束位置与原版保持一致。'}.get(k,'原始正交相机朝向。只调整取景范围，左右共用灯光、比例与姿态。')
 emit('后颈修复','neck_',k,'after','before','修复前 · E02',desc,title=title)
for k in keys:
 emit('全身环视','',k,'bare','shoe','N01 · 鞋袜','同一身体的两个视图层。左侧穿鞋，右侧赤足。保持头位和骨长，鞋底与赤足相差 0.018 BU。按 Q 在两种单图间切换。')
for k in keys:
 emit('角色比例','shoe_',k,'shoe',(K,k),'E01 · K','正交相机与基准对齐。对照 E01 K 看肩宽、腕位和腿轴，按 V 切至 A03 校服。',(A,k))
for k in ['front','l45','l90','r90','back']:
 emit('原版对照','prev_',k,'bare',(E,'flat_'+k),'原 E02 · 赤足','同机位的两版完整身体。观察小腿下段、踝部与前掌。S 滑动，滚轮放大，拖动平移。',title='赤足 · '+old[k]['title'])
for k in keys:
 emit('原版对照','worn_',k,'shoe',(E,k),'原 E02 · 鞋袜','对照两版短袜上缘和小腿下段。低帮鞋沿用原件。原版全身渲染的漫反射次数与整合版有差异。',title='鞋袜 · '+old[k]['title'])
details=[
 ('legs','膝下与双足','同版穿脱鞋袜，观察腿轴和两足朝向。'),
 ('ankle','踝部与脚背','用全身棚灯核对踝部、脚背和前掌的明暗过渡。'),
 ('arch','足弓与支撑','观察足弓下缘和前后支点。'),
 ('court','短袜与低帮鞋','检查两侧袜口和鞋底，鞋袜各自独立。'),
 ('knees','双膝与小腿','对照膝轴与小腿往足踝的收束。'),
 ('knee_side','膝后侧面','膝后弧线和小腿的侧面转折。'),
 ('half_front','上身正面','检查可拆头、鬓发与运动服领口。'),
 ('neckL','左颈与肩线','保持头颈接续和 K 版鬓发。'),
 ('neckR','右颈与肩线','侧面复核后颈的新弧度。'),
 ('nape','后颈与短发','保留整个后发和上衣，从原近景查找接缝。'),
 ('upper','肩颈过渡','检查肩线和衣领，没有调整肩宽。'),
 ('wrist','左腕与前臂','核对腕口和手背交界，手部形态键沿用 E02。'),
 ('wristR','右腕与前臂','检查右侧的腕部收束及与左侧的差异。')]
for k,title,note in details:
 emit('局部接续','',k,'shoe' if k=='court' else 'bare','shoe' if k=='legs' else (E,k),
       '沿用 · 整合版鞋袜' if k=='legs' else '原 E02',note,single=k!='legs',title=title)
assert len({s['id']for s in items})==len(items)
if not partial:
 assert len(items)==104,len(items)
 assert len(ledger)==114 and {p for p in files if p.startswith('review/')}==set(ledger)
for url,h in files.items():
 assert sha(P/url)==h,url
 with Image.open(P/url)as im: assert im.format=='PNG';im.verify()
data=dict(shots=items,ruler=dict(centerZ=.578,spanZ=1.227,soleZ=.018),chains=chains,ready=len(ledger),total=114)
(P/'records/gallery.js').write_text('window.E02='+json.dumps(data,ensure_ascii=False,indent=1)+';\n')
write(P/'qa/registered.json',dict(preview=partial,model=digest,frames=len(ledger),items=len(items),urls=files,references=registered))
print(len(items),'viewer entries',len(files),'PNGs',len(ledger),'new Cycles',len(registered),'old camera matches')

