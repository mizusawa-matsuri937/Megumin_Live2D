"""Offline FK / reach and support solves. Everything baked to ordinary Blender channels."""
import sys,json,numpy as np
from pathlib import Path
from scipy.spatial.transform import Rotation as R
from scipy.optimize import least_squares
from functools import lru_cache
import skin
from skin import P,spine,arm,feet,neck,hands
W=P/'work'
B=json.loads((P/'team/02/bones.json').read_text())
J=json.loads((P.parent/'E02-neck/records/joints.json').read_text())['joints']
pt=lambda k:np.array(J[k]['xyz'])
D=lambda a:R.from_rotvec(np.asarray(a),degrees=True)
X=lambda a:D([a,0,0])
Y=lambda a:D([0,a,0])
Z=lambda a:D([0,0,a])
norm=np.linalg.norm
unit=lambda a:a/norm(a)
def rot(a,b):
 a=unit(a);b=unit(b);c=np.cross(a,b)
 return R.from_rotvec(c*np.arctan2(norm(c),a@b)/max(norm(c),1.e-12))
def m4(q,pivot):
 m=np.eye(4);m[:3,:3]=q.as_matrix();m[:3,3]=pivot-q.apply(pivot)
 return m
def fk(q,root):
 out={}
 for b in B:
  k=b['name'];p=b['parent'];m=m4(q.get(k,R.identity()),np.array(b['head']))
  if k=='root':m[:3,3]+=root
  out[k]=out[p]@m if p else m
 return out
def mov(T,v):return T[:3,:3]@v+T[:3,3]
def arm_pose(side,plane='side',elev=24,elbow=0,twist=0,wrist=0,deviate=0,swivel=0,spread=None,hand='open',roll=0,**kw):
 s=1 if side=='L' else -1
 S,E,W=[pt(k+'.'+side)for k in ('shoulder','elbow','wrist')]
 a=unit(E-S);f=unit(W-E)
 base=np.rad2deg(np.arctan2(s*a[1],-a[2]))
 if plane=='side':
  lift=(elev-base)*.205
  C=X(s*lift);U=X(s*(elev-base))
 else:
  progress=min(1.,abs(elev)/80)
  lift=.135*max(0,elev)
  C=Z(-s*10*progress)*X(s*lift)
  r=np.deg2rad(elev)
  u=np.deg2rad((1-progress)*base+progress*10 if spread is None else spread)
  target=np.array([np.sin(r)*np.cos(u),s*np.sin(u),-np.cos(r)*np.cos(u)])
  U=rot(C.apply(a),target)*C
 U=D(U.apply(a)*swivel)*U
 fore=D(np.array(J['elbow.'+side]['axes_xyz'][0])*elbow)
 ax=np.array(J['wrist.'+side]['axes_xyz'])
 tw=D(f*twist);handR=tw*D(ax[0]*wrist+ax[2]*deviate+ax[1]*roll)
 q={k+'.'+side:r for k,r in zip(['clavicle','scapula','upper_arm','forearm','twist','hand'],[C,X(s*lift*.24),C.inv()*U,fore,tw,handR])}
 q.update({k:D(v) for k,v in hands.rotations(side,hand).items()})
 return q

def grip(side,high=False):
 s=1 if side=='L' else -1
 S,E,W=[pt(k+'.'+side)for k in ('shoulder','elbow','wrist')]
 c,axis,rad,length=hands.rod(side)
 h=pt('clavicle.'+side)
 C=Z(-s*8)*X(s*(19 if high else 7))
 o=h+C.apply(S-h)
 tg=np.array([.242 if high else .304,s*.119,1.129 if high else .815])
 dir=np.array([0.,-s,0.])
 jaxis=np.array(J['elbow.'+side]['axes_xyz'][0]);f=unit(W-E)
 ha=np.array(J['wrist.'+side]['axes_xyz'])
 def calc(t):
  U=D(t[:3]);F=D(jaxis*t[3]);tw=D(f*t[4]);H=tw*D(ha[0]*t[5]+ha[2]*t[6])
  e=o+U.apply(E-S);w=e+(U*F).apply(W-E)
  full=U*F*H
  return [U,F,tw,H],e,w,w+full.apply(c-W),full.apply(axis)
 def loss(t):
  (U,F,tw,H),e,w,r,n=calc(t)
  goal=np.array([.09 if high else .127,s*.175,.999 if high else .747])
  return np.r_[(r-tg)*15000,(n-dir)*1800,(e-goal)*8,t[:3]/240,(t[3]-(42 if high else 76))/100,t[4]/85,t[5]/35,t[6]/19]
 sols=[]
 for v in [-60,-25,10,55,95,135]:
  start=[s*12,-106 if high else -27,s*v,36 if high else 67,s*35,0,0]
  r=least_squares(loss,start,bounds=([-180,-180,-180,-8,-85,-40,-24],[180,180,180,125,85,40,24]),max_nfev=320)
  sols.append(r)
 t=min(sols,key=lambda r:r.cost).x
 (U,F,tw,H),e,w,c,n=calc(t)
 print('GRIP',side,high,np.round(t,2),e.round(3),w.round(3),'error',norm(tg-c),norm(dir-n))
 assert norm(tg-c)<1.e-5 and norm(dir-n)<1.e-5
 return {k+'.'+side:r for k,r in zip(['clavicle','scapula','upper_arm','forearm','twist','hand'],[C,X(s*(4 if high else 2)),C.inv()*U,F,tw,H])}

def leg(q,a,hip=0,knee=0,side=0,foot=None,ball=0,toes=0):
 s=1 if a=='L' else -1
 H=X(side*s)*Y(-hip);K=Y(knee)
 q['thigh.'+a]=H;q['shin.'+a]=K
 q['foot.'+a]=(H*K).inv()*Y(-foot) if foot is not None else R.identity()
 q['ball.'+a]=Y(-ball);q['toes.'+a]=Y(-toes)
def legdelta(q,a):
 h,k,f=[pt(n+'.'+a)for n in ('hip','knee','ankle')]
 H=q.get('thigh.'+a,R.identity());K=q.get('shin.'+a,R.identity())
 return h+H.apply((k-h)+K.apply(f-k))-f
floor_np=np.load(W/'feet.npz')['v'].astype(float)
@lru_cache(None)
def sole(angle,b,t):
 p=floor_np[floor_np[:,1]>0]
 v=feet.planar(p,feet._field(p),[angle,b,t])
 d,i,j=feet.support_offset(p,v)
 # Use all N01 sampling points of the rigid sole, including the forefoot.
 shoe=np.load(W/'shoeL3_eval.npz')['v'].astype(float)
 u=feet.planar(shoe,feet._field(shoe),[angle,b,t])
 ds,ii,jj=feet.support_offset(shoe,u,'shod')
 return np.array([d[0],0,max(d[2],ds[2])])

def legs(q,pose,t):
 root=np.zeros(3)
 def both(**kw):
  for a in 'LR':leg(q,a,**kw)
 if pose in ('sit','squat'):
  angle,k=(88.4,85.0) if pose=='sit' else (22.,35.)
  both(hip=angle*t,knee=k*t,foot=0)
  root=-legdelta(q,'L')
 elif pose in ('step','heel','tip','fore','light'):
  beta={'step':20,'heel':19,'tip':16,'fore':23,'light':9}[pose]*t
  d=sole(-beta,beta*.75,beta*.25)
  if pose=='step':
   # Front heel lands, rear foot pivots about the ball. Solve both heights.
   n=sole(9*t,0,0)
   leg(q,'L',hip=16*t,knee=1.8*t,foot=9*t)
   left=legdelta(q,'L')
   root[2]=n[2]-left[2]
   def error(x):
    leg(q,'R',hip=x[0],knee=x[1],foot=-beta,ball=beta*.75,toes=beta*.25)
    return np.r_[(legdelta(q,'R')[2]+root[2]-d[2])*1e5,(x[0]+9*t),.32*(x[1]-16*t)]
   opt=least_squares(error,[-9*t,15*t],bounds=([-25,-3],[28,55]));error(opt.x)
   root[0]=d[0]-legdelta(q,'R')[0]
  elif pose=='heel':
   def error(x):
    leg(q,'R',hip=x[0],knee=x[1],foot=-beta,ball=beta*.75,toes=beta*.25)
    return (legdelta(q,'R')-d)[[0,2]]*1000
   result=least_squares(error,[14*t,22*t])
   error(result.x)
  else:
   # Roll the body over the toe contacts while retaining both ankle heights.
   both(hip=-2.7*t,foot=-beta,ball=beta*.75,toes=beta*.25)
   root=d-legdelta(q,'L')
 elif pose=='lift':
  leg(q,'R',side=-8.0*t,foot=0)
  root=-legdelta(q,'R')
  leg(q,'L',hip=47*t,knee=67*t,side=8*t,foot=-19*t)
 elif isinstance(pose,dict):
  leg(q,pose.get('a','L'),**{k:v*t for k,v in pose.items() if k!='a'})
  # Single ankle tests: flex slightly at hip and knee to keep the sole clear.
  if 'foot' in pose and not 'hip' in pose:
   leg(q,'L',hip=21*t,knee=36*t,**{k:v*t for k,v in pose.items()})
 return root

def scaled(q,t):return {k:R.from_rotvec(r.as_rotvec()*t) for k,r in q.items()}
def relaxed(side):return dict(elev=10.5,elbow=2.5,swivel=(-1 if side=='L' else 1)*23,twist=(1 if side=='L' else -1)*9,hand='relaxed')
def front(e,**kw):return dict(plane='front',elev=e,**kw)
def pose(rec,t):
 q={}
 if t==0 or rec['id'] in ('P00','P19'):return {},np.zeros(3)
 for fn,key in [(spine.rotations,'spine'),(neck.neck_angles,'neck')]:
  if key in rec:q.update({k:D(np.array(v)*t) for k,v in fn(**rec[key]).items()})
 if 'pelvis'in rec:
  q['pelvis']=Z(t*rec['pelvis'])
  for side in 'LR':q['thigh.'+side]=q['pelvis'].inv()
 for a in 'LR':
  if rec.get('pole')=='both':u=grips[(a,rec['id']=='P08')]
  elif a in rec:u=arm_pose(a,**rec[a])
  else:continue
  q.update(scaled(u,t))
 root=legs(q,rec.get('legs'),t)
 T=fk(q,root)
 q.update({k:D(v) for k,v in neck.hair_angles(*(T[k] for k in ['head','upper_arm.L','upper_arm.R','upper_chest'])).items()})
 return q,root

def recipes():
 rec=[]
 def add(i,title,group='poses',stress=False,**kw):
  rec.append(dict(id=i,title=title,group=group,stress=stress,**kw))
 def full(i,name,**kw):
  if i not in (0,19,7,8):
   for a in 'LR':kw.setdefault(a,relaxed(a))
  add(f'P{i:02}',name,**kw)
 full(0,'中性 A-Pose')
 full(1,'放松站立')
 full(2,'低头侧看',neck=dict(yaw=19,pitch=11,roll=3))
 full(3,'单手抬至肩侧',R=front(32,spread=26,elbow=103,swivel=-14,hand='spread',twist=-25),neck=dict(yaw=-7,roll=4))
 full(4,'双臂前伸',L=front(83,elbow=-3,spread=8,hand='spread'),R=front(83,elbow=-3,spread=8,hand='spread'))
 full(5,'单手举高',L=dict(elev=143,elbow=12,hand='spread',twist=23),neck=dict(pitch=-6,yaw=6))
 full(6,'单手靠腰',L=front(-33,spread=31,elbow=101,swivel=32,wrist=10,hand='relaxed'),spine=dict(turn=-6))
 full(7,'双手平握验证杆',pole='both',glove=True)
 full(8,'双手举杆',pole='both',glove=True,neck=dict(pitch=-8))
 full(9,'咏唱准备',R=front(58,spread=24,elbow=18,twist=-42,hand='spread'),L=front(4,spread=20,elbow=81,swivel=38,hand='half'),neck=dict(yaw=-15,pitch=5,roll=3),spine=dict(turn=11,side=3),legs='heel')
 full(10,'轻微前倾',spine=dict(pitch=13),neck=dict(pitch=-5))
 full(11,'坐姿',legs='sit',spine=dict(pitch=6),L=front(15,spread=16,elbow=61,hand='relaxed'),R=front(15,spread=16,elbow=61,hand='relaxed'))
 full(12,'轻蹲',legs='squat',spine=dict(pitch=15),neck=dict(pitch=-8),L=front(33,spread=22,elbow=12,hand='relaxed'),R=front(33,spread=22,elbow=12,hand='relaxed'))
 full(13,'单腿支撑',legs='lift',L=dict(elev=46,elbow=4,hand='relaxed'),R=dict(elev=49,elbow=9,hand='spread'),spine=dict(side=-3))
 full(14,'前迈与后脚蹬地',legs='step',L=front(-17,spread=12,elbow=3,hand='relaxed'),R=front(19,spread=14,elbow=15,hand='relaxed'),spine=dict(turn=5))
 full(15,'单脚提踵',legs='heel')
 full(16,'双脚轻踮',legs='tip',spine=dict(pitch=5),L=dict(elev=27,hand='relaxed'),R=dict(elev=27,hand='relaxed'))
 full(17,'转身抬手',spine=dict(turn=22),neck=dict(yaw=-12),L=front(57,spread=27,elbow=45,hand='spread'))
 full(18,'深屈肘与旋前',L=dict(elev=31,elbow=119,twist=52,hand='relaxed'),stress=True)
 full(19,'恢复静止')
 for key,angles in [('yaw',[-45,-30,-15,15,30,45]),('pitch',[-20,-10,10,20,30]),('roll',[-20,-10,10,20])]:
  for a in angles:
   name={'yaw':'转头','pitch':'俯仰','roll':'歪头'}[key]
   add('N'+key+str(a),name+f' {a:+}°','neck',abs(a)==max(angles),neck={key:a})
 add('Ncombo','头颈与胸廓反向转动','neck',neck={'yaw':-18,'pitch':7},spine={'turn':23})
 for plane in ('side','front'):
  for a in [45,90,120,145]:
   add('S'+plane+str(a),('侧抬' if plane=='side' else '前抬')+f' {a}°','neck',a>=120,L=dict(plane=plane,elev=a))
 for n in [0,30,60,90,120,130]:
  add(f'E{n}',f'屈肘约 {n}°','arms',n>=120,L=dict(elbow=n-11))
 for n in [-60,-30,30,60]:add(f'T{n}',f'前臂轴转 {n:+}°','arms',L=dict(twist=n))
 for k,angle in [('wrist',25),('deviate',12)]:
  for n in [-angle,angle]:add('W'+k+str(n),('腕屈伸' if k=='wrist' else '腕偏转')+f' {n:+}°','arms',L={k:n},glove=True,cuff=True)
 for hn,title in zip(['relaxed','open','half','fist','index','thumb','spread','tip'],['放松','伸掌','半握','握拳','食指弯曲','拇指对掌','张指','末节弯曲']):
  for glove in (False,True):
   add(('G' if glove else 'H')+hn,title+(' · G02' if glove else ' · 原手'),'arms',hn=='fist',L=dict(hand=hn),R=dict(hand=hn),glove=glove)
 add('Hrod','左手握杆','arms',pole='left',glove=True)
 for k,angles in [('pitch',[-10,10,20,30]),('turn',[-30,-15,15,30]),('side',[-20,-10,10,20])]:
  for a in angles:add('B'+k+str(a),{'pitch':'俯仰','turn':'转体','side':'侧弯'}[k]+f' {a:+}°','legs',abs(a)>=30,spine={k:a})
 add('Bcounter','骨盆与胸廓相对旋转','legs',pelvis=-6,spine={'turn':18})
 for a in [-12,30,60,90]:add('L'+str(a),f'髋屈伸 {a:+}°','legs',a>=90,legs=dict(hip=a))
 add('Lout','侧抬 20°','legs',legs=dict(side=20))
 for a in [15,30,60,90,120]:
  add('K'+str(a),f'屈膝约 {a}°','legs',a>=120,legs=dict(knee=a-5.3))
 for k,title,v in [('up','踝背屈',dict(foot=18)),('down','踝跖屈',dict(foot=-22)),('toe','脚趾弯曲',dict(foot=0,toes=-15)),('ball','前掌弯曲',dict(foot=0,ball=14)),('fore','前掌支撑','fore'),('light','微踮','light')]:
  add('F'+k,title,'feet',legs=v)
 return rec
if __name__=='__main__':
 grips={(a,h):grip(a,h) for h in (False,True) for a in 'LR'}
 rows=recipes();states={};trans={}
 for i,rec in enumerate(rows):
  start=101+i*6
  rec['frames']={'start':start,'quarter':start+1,'mid':start+2,'late':start+3,'target':start+4,'return':start+5}
  if i<20:rec['main']=i+1
  for lab,t in zip(rec['frames'],[0,.25,.5,.75,1.,0]):
   q,root=pose(rec,t)
   T=fk(q,root)
   if lab=='target':
    trans[rec['id']]={k:v.tolist()for k,v in T.items()if k in ['upper_chest','chest','upper_arm.L','upper_arm.R','clavicle.L','clavicle.R','neck_lower','neck_upper','head','scapula.L','scapula.R','hair.L','hair.R','hair_tip.L','hair_tip.R','forearm.L','forearm.R','hand.L','hand.R','thigh.L','shin.L','thigh.R','shin.R']}
   key=rec.get('pole') if t==1 else None
   data=dict(id=rec['id'],step=lab,t=t,root=root.tolist(),pole=key,glove=rec.get('glove',False) and t!=0,cuff=rec.get('cuff',False) and t!=0,q={k:r.as_quat(scalar_first=True).tolist() for k,r in q.items() if r.magnitude()>1.e-8})
   states[rec['frames'][lab]]=data
   if lab=='target' and i<20:states[i+1]=data
  if i<20: print(rec['id'],'root',np.array(states[i+1]['root']).round(3),'W/L',mov(np.array(trans[rec['id']]['hand.L']),pt('palm.L')).round(3))
 for k,d in [('poses',rows),('states',states),('transforms',trans)]: (P/'records'/f'{k}.json').write_text(json.dumps(d,ensure_ascii=False,indent=1 if k=='poses' else None,allow_nan=False)+'\n')
 print(len(rows),'tests',len(states),'frames')
