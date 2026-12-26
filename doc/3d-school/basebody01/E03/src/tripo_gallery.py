from pathlib import Path
import json,hashlib,subprocess,html
P=Path(__file__).resolve().parents[1]
read=lambda n:json.loads((P/n).read_text())
q=read('qa/tripo.json');native=read('qa/native.json');model=read('records/tripo-model.json');poses=read('tripo/samples.json')
render=[x for x in map(json.loads,(P/'records/frames.jsonl').read_text().splitlines())if x['source_sha256']==model['sha256']]
ledger={x['path']:x for x in map(json.loads,(P.parent/'E02-neck/records/frames.jsonl').read_text().splitlines())}
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
thumbs=P/'art/thumb';thumbs.mkdir(exist_ok=True)
def thumb(src):
 path=thumbs/(hashlib.sha256(src.encode()).hexdigest()[:16]+'.png')
 if not path.exists():
  subprocess.run(['sips','--resampleHeight','200',str(P/src),'--out',str(path)],stdout=subprocess.DEVNULL,check=True)
 return str(path.relative_to(P))
def group(d,tag):
 return [x for x in d if 'T'+str(x['frame']-1).zfill(2)==tag]
def entry(r):
 k=r['cam'];a={'front':0,'back':180,'above':360,'below':361}.get(k)
 if a==None:a=int(k[1:])*(1 if k[0]=='l' else -1)
 name={'front':'正面','back':'背面','above':'俯视','below':'仰视'}.get(k,('左' if k.startswith('l') else '右')+str(abs(a))+'°')
 src=r['path'];assert (P/src).exists() and sha(P/src)==r['sha256']
 cam=hashlib.sha256(json.dumps([r['matrix'],r['ortho'],r['wh']]).encode()).hexdigest()[:11]
 data=dict(src=src,thumb=thumb(src),angle=a,label=name,pair=cam,mode='clay' if r['clay'] else 'material',variant='鞋袜' if r['shoe'] else '赤足',source='Blender 5.3 · Cycles / Metal · '+str(r['samples'])+' samples')
 if 'scale' not in r and k not in ('above','below'):data.update(ruler=dict(zTop=1.1915,zBottom=-.0355,sole=0 if r['shoe'] else .018))
 return data
items=[];photos={p['id']:[entry(r) for r in group(render,p['id'])]for p in poses}
for p in poses:
 tag=p['id'];frames=photos[tag][:]
 z=q['test'][tag];s=z['contact']['shirt']['contacts'];k=z['contact']['shorts']['contacts']
 note='第 %d 帧 · '%p['frame']+p['take']+(' / '+str(p['sample']) if p['sample'] else '')
 note+='。关闭遮挡检查，上衣接触 %d 对，短裤 %d 对。'%(s,k)
 if 'mesh' in z:note+='身体全量自交 %s 对。'%format(z['mesh']['all_intersections'],',')
 else:note+='衣物检查未含手和腕，未全查身体自交。'
 if tag=='T06':note+='高举时腋下穿插可见，未通过。'
 if tag.startswith('T1') and int(tag[1:])>=16 and tag!='T19':note+='Tripo 预设没有提供座椅。'
 art='art/rig/'+tag+'.png'
 frames.append(dict(src=art,thumb=thumb(art),angle=0,mode='rig',variant='Tripo',label='骨架与线框',pair='raw-p2',source='Tripo 原网格回读 · 两幅正交投影',note='工程辅助图。网格和骨架取自 Tripo 独立工程，不代表高模实渲。'))
 items.append(dict(id=tag,title=p['title'],group='poses',defaultIndex=0,frames=frames,note=note))
for shoe in [True,False]:
 fr=[]
 for r in group(render,'T00'):
  if r['shoe']!=shoe or r['clay']:continue
  k=r['cam'];base='review/'+('shoe/' if shoe else 'bare/')+k+'.png';old=ledger[base]
  assert old['source_sha256']==model['source'] and abs(old['scale']-r['ortho'])<1e-6
  assert max(abs(u-v)for x,y in zip(old['matrix'],r['matrix'])for u,v in zip(x,y))<1e-6
  assert [old['w'],old['h']]==r['wh']
  src='../E02-neck/'+base;assert sha(P/src)==old['sha256']
  fg=entry(r);fg['variant']='E03';fr+=[fg,{**fg,'variant':'N01','src':src,'thumb':thumb(src),'source':'E02 N01 归档原片 · 已校验矩阵和画幅'}]
 if fr:items.append(dict(id='RA' if shoe else 'RB',title='鞋袜 · N01 同机位' if shoe else '赤足 · N01 同机位',group='rest',note='N01 原片与 Tripo 接入后中性姿态。按 S 拖动分界，H 显示头高尺。',frames=fr,defaultView='slide'))
def chapter(id,title,group,tags,note):
 frames=[]
 for step,tag in zip(['start','mid','target','return'],tags):
  a=next((x for x in photos[tag]if x['label']=='正面'and x['mode']=='material'and x['variant']=='鞋袜'),None)
  if a:frames.append({**a,'step':step,'note':tag+' 真实采样'})
 if len(frames)==len(tags):items.append(dict(id=id,title=title,group=group,note=note,frames=frames,defaultIndex=min(2,len(frames)-1)))
chapter('A1','上举过程','neck',['T00','T05','T06','T19'],'Tripo 庆祝动作。中性帧取 N01 原尺度，上举两个采样共用放宽的画幅，便于观察完整指尖。高举样本未通过。')
def extra(id,title,key,tags,reason):
 frames=[]
 for tag in tags:
  for z in photos[tag]:
   if z['mode']=='material':frames.append({**z,'variant':tag+' · '+z['variant']})
 if frames:items.append(dict(id=id,title=title,group=key,note=reason,frames=frames))
extra('H','手臂与掌腕','arms',['T18','T14','T05'],'坐姿举手、前伸与双臂上抬。可切换试件放大指尖及腕部。')
extra('L','髋膝与下肢','legs',['T09','T01','T18'],'迈步、站立和坐姿。接触与几何问题见右上 QA。')
extra('F','赤足与穿鞋','feet',['T09','T00'],'同一件身体切换视图层。动作保留 Tripo 原始关节关系，部分鞋底低于基面。')
for p in poses:
 tag=p['id'];art='art/rig/'+tag+'.png'
 items.append(dict(id='R'+tag[1:],title=p['title'],group='tech',frames=[dict(src=art,thumb=thumb(art),mode='rig',variant='P2.0',label='正视与右斜',pair='raw-p2')],note='直接读取 Tripo 的 65 骨和 P2.0 网格。图中线条按 Blender 的三角化结果绘制，原 FBX 以四边面为主。'))
for tag,cam in [('T09','r45'),('T06','front'),('T01','front'),('T14','r45'),('T18','r45')]:
 fr=[]
 for name,variant in [('tripo-check','最近面'),('tripo-layers','跨层插值')]:
  src='work/'+name+'/'+tag+'/shoe_'+cam+'.png'
  if (P/src).exists():fr.append(dict(src=src,thumb=thumb(src),variant=variant,pair='pilot'+tag,label='低成本试渲',source='同一 Tripo 动作 · 同机位 Cycles 5 样本'))
 if len(fr)==2:items.append(dict(id='C'+tag[1:],title=poses[int(tag[1:])]['title'],group='compare',frames=fr,defaultIndex=1,defaultView='slide',note='同一套 Tripo 骨架和动作。比较两种向 N01 分层网格传递权重的结果。可见穿插减少，几何仍未通过。'))
data=dict(home='T09',model='model/'+model['file'],report='report.html',qa='qa/tripo.json',items=items,links=[dict(title='Tripo 原始网格和动作',href='tripo/Tripo_P2_five_actions.blend'),dict(title='原始 FBX',href='tripo/E03_P2_tests.fbx'),dict(title='Tripo 任务台账',href='tripo/tasks.json')])
(P/'art/data.js').write_text('window.E03='+json.dumps(data,ensure_ascii=False)+';\n')
index=(P/'team/12/index.html').read_text().replace('全身关节试弯与运动变形验收','Tripo 绑定试验 · 未通过').replace('Megumin_BaseBody_E03.blend',model['file'])
(P/'index.html').write_text(index)
print(len(render),len(items),'T09 geometry and poses')
