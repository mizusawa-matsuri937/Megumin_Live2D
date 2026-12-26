from studio import *
from math import degrees,atan2,asin
def direction(a):
 if a==0:return 'front','正面'
 if abs(a)==180:return 'back','背面 180°'
 d='右' if a<0 else '左'
 return ('r' if a<0 else 'l')+str(abs(a)),d+('前' if abs(a)<90 else ('侧' if abs(a)==90 else '后'))+f' {abs(a)}°'
def catalog():
 L=[]
 def add(key,group,title,target=None,a=0,e=0,scale=None,res=(1440,1440),spin=False,m=None,**kw):
  if m is None:m=view(target,a,e)
  else:a=round(degrees(atan2(m[1][2],m[0][2])),2);e=round(degrees(asin(max(-1,min(1,m[2][2])))),2)
  L.append(dict(id=key,group=group,title=title,angle=a,elevation=e,spin=spin,w=res[0],h=res[1],m=m,scale=scale,frame=len(L)+1,**kw))
 for full in (True,False):
  angles=([0]+list(range(-15,-180,-15))+[180]+list(range(165,0,-15))) if full else [0,-30,-45,-60,-90,-135,180,135,90,60,45,30]
  for a,e in [(a,0) for a in angles]+[(0,24),(0,-12)]:
   id0,name=direction(a) if not e else (('above','俯视 24°') if e>0 else ('below','仰视 12°'))
   if full:add(id0,'full',name,(.035,0,.578),a,e,1.227,(1440,2560),not e)
   else:add('half_'+id0,'half','半身 · '+name,(.038,0,.905),a,e,.556,(1500,1800),not e)
 for a in [0,-30,-45,-60,-75,-90,90,75,60,45,30]:
  k,name=direction(a);add('head_'+k,'head','头肩 · '+name,(.060,0,1.003),a,0,.353,(1440,1620),True)
 for k,title,t,a,e,scale in [
  ('face','正脸 · 眼睛与浅笑',(.085,0,1.034),0,0,.214),
  ('jaw','下巴与颈部 · 正面',(.067,0,.941),0,0,.159),
  ('jawR','下巴与颈部 · 右侧',(.063,0,.945),-90,0,.195),
  ('jawL','下巴与颈部 · 左侧',(.063,0,.945),90,0,.195),
  ('low','斜下方 · 下颌与颈根',(.067,0,.943),-40,-32,.174),
  ('under','仰视 · 下颌底部',(.062,0,.95),20,-47,.185),
  ('nape','后颈与短发',(.032,0,.939),180,-19,.198),
  ('napeR','右后侧 · 后发与翻领',(.043,0,.937),-136,-15,.204),
  ('napeL','左后侧 · 后发与翻领',(.043,0,.937),136,-15,.204),
  ('neckline','颈根与衣领',(.071,0,.919),15,-5,.156),
  ('locksL','左鬓发与左肩',(.065,.051,.893),68,5,.202),
  ('locksR','右鬓发与右肩',(.065,-.051,.893),-68,5,.202),
  ('locks','双鬓发、披肩与编绳',(.074,0,.877),0,3,.255),
  ('crown','俯视 · 发顶与双肩',(.043,0,.98),-28,34,.414)]:
  add(k,'head',title,t,a,e,scale)
 names='upper collar braid tie handR handL palmR palmL cuffR cuffL fingers belt waist hem coat legs knees boots laces sole'.split()
 for i,c in file('C26B_02.json')['shots'].items():
  k=names[int(i)-11];add(k,'detail',c['name'].split('  ')[-1],m=c['m'],scale=c['ortho_scale'],res=(1344,1344),before='../body01/stageC2-6b/review/color/'+k+'.png',beforeTitle='C26B · 身体定稿')
 for sign,let,title in [(-1,'R','右'),(1,'L','左')]:
  add('clasp'+let,'detail','胸扣与垂带 · '+title+'侧',(.101,0,.834),90*sign,0,.060,res=(1344,1344))
 for i,k,n in [(1,'front','正面'),(2,'m45','右前 45°'),(3,'p45','左前 45°'),(9,'face','正脸特写')]:
  d=file('D02.json')['shots'][str(i)];m=np.array(d['m']);T=transform('fit');q=PARAM['fit'][2]/H0
  m[:3,3]=T[:3,:3]@m[:3,3]+T[:3,3]
  m[:3,:3]=(T[:3,:3]/q)@m[:3,:3]
  add('match_'+k,'compare','D02 · '+n,m=m.tolist(),scale=d['ortho_scale']*q,res=(1320,1620),before='../stage1g/blender_d02/review/d02/'+k+'.png',beforeTitle='D02 · 原始定稿',desc='按装配矩阵同步变换 D02 原相机和正交画幅，对照相同视线与构图下的角色身份。')
 for k,label,a in [('neckL','左侧',90),('neckR','右侧',-90),('rearL','左后 105°',105),('rearR','右后 105°',-105)]:
  add(k,'head',label+' · 后颈与领座',(.0538,0,.94987) if abs(a)==105 else (.039,0,.952),a,0,.123 if abs(a)==105 else .109,(1536,1536))
 assert len({x['id'] for x in L})==len(L)
 return L
