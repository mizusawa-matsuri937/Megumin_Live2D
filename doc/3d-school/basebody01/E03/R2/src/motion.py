import sys,json
from pathlib import Path
base=Path(__file__).resolve().parents[1];sys.path.insert(0,str(base.parent/'src'))
from poses import *
from roll import adjust
from scipy.ndimage import gaussian_filter1d
from scipy.optimize import brentq
data=json.loads((base/'records/source.json').read_text())
source={d['name']:d for d in B}
def target(k):
 row=data[k];walk=k.startswith('walk')
 R0=lambda n:R.from_matrix(np.array(row[n]['R']))
 vec=lambda n:R0(n).as_rotvec(degrees=True)
 x=lambda n:np.array(row[n]['x'])
 q={}
 def put(n,A):
  par=source[n]['parent'];q[n]=glob.get(par,R.identity()).inv()*A
  glob[n]=A
 glob={}
 pelvis=vec('Hips')*np.array([.5,.19,.84])
 upper=vec('Spine2')*np.array([.64,.18,.85])
 # Reduce the template thoracic pitch without shifting the entire skull forward.
 upper[1]=np.clip(upper[1],-.7,1.4)
 for n,t in zip(['pelvis','lumbar','spine','chest','upper_chest'],[0,.34,.65,.9,1.]):
  put(n,D(pelvis*(1-t)+upper*t))
 head=vec('Head')*np.array([.40,.24,.68])
 head[1]=np.clip(2.4+head[1],1.,4.5)
 mid=upper*.65+head*.35;mid[1]=-4.0
 put('neck_lower',D(mid));mid[1]=-2.1;put('neck_upper',D(mid));put('head',D(head))
 for a,n,s in [('L','Left',1),('R','Right',-1)]:
  armv=x(n+'ForeArm')-x(n+'Arm'); fv=x(n+'Hand')-x(n+'ForeArm')
  axis=unit(pt('elbow.'+a)-pt('shoulder.'+a));fore=unit(pt('wrist.'+a)-pt('elbow.'+a))
  sw=vec(n+'Shoulder')
  cl=D(sw*[.26,.19,.56])
  put('clavicle.'+a,cl);put('scapula.'+a,cl)
  # Preserve direction and counter-swing. Clamp lateral flair at the shoulder.
  u=unit(armv);u[0]*=.81;u[1]=s*np.clip(.49*abs(u[1])+.064,.143,.23)
  u=unit(u)
  ff=unit(fv);ff[0]*=.78;ff[1]=s*np.clip(.42*(s*ff[1])+.036,-.028,.125)
  ff=unit(ff)
  ua=rot(axis,u)
  fa=rot(ua.apply(fore),ff)*ua
  put('upper_arm.'+a,ua);put('forearm.'+a,fa)
  # Separate swing and axial roll using the imported wrist quaternion.
  handrot=fa.inv()*R0(n+'Hand');rv=handrot.as_rotvec(degrees=True)
  twist=np.clip(rv@fore,-59,59)
  swing=rv-fore*(fore@rv)
  roll=D(fore*twist*.86)
  put('twist.'+a,fa*roll)
  wrist=fa*roll*D(swing*min(.16,4/max(norm(swing),.01)))
  put('hand.'+a,wrist)
  relaxed=hands.rotations(a,'relaxed');half=hands.rotations(a,'half')
  for bn,v in relaxed.items():
   u={'thumb':.09,'pinky':.28,'ring':.24,'middle':.18,'index':.11}[bn.split('.')[0]]
   q[bn]=D((1-u)*v+u*half[bn])
  hipvec=unit(x(n+'Leg')-x(n+'UpLeg'));shvec=unit(x(n+'Foot')-x(n+'Leg'))
  def pitch(v):return np.rad2deg(np.arctan2(v[0],-v[2]))
  h=pitch(hipvec);g=pitch(shvec)
  dt=pitch(unit(pt('knee.'+a)-pt('hip.'+a)))
  ds=pitch(unit(pt('ankle.'+a)-pt('knee.'+a)))
  # Retain Tripo flexion and swing direction, soften the fully locked knee and long stride.
  flex=max(6.4,(h-g)*.78+3.3) if walk else max(4.5,(h-g)*.6+2)
  ht=(.44*h+.56*g)*.76+.56*flex
  gt=ht-flex
  thigh=Y(dt-ht)*X(s*np.clip((s*hipvec[1]*35)-1.,-3,3))
  shin=Y(ds-gt)*X(s*np.clip(s*shvec[1]*19-1,-3,3))
  put('thigh.'+a,thigh);put('shin.'+a,shin)
  fr=vec(n+'Foot')
  pitchfoot=float(np.clip(-fr[1]*.48,-26,11)) if walk else 0.
  if abs(pitchfoot)<3:pitchfoot*=.2
  put('foot.'+a,Y(-pitchfoot)*Z(s*3.5))
  q['ball.'+a]=Y(min(0.,pitchfoot)*.53);q['toes.'+a]=Y(min(0.,pitchfoot)*.22)
 adjust(k,q,fk)
 T=fk(q,np.zeros(3))
 q.update({j:D(v) for j,v in neck.hair_angles(*(T[k]for k in ['head','upper_arm.L','upper_arm.R','upper_chest'])).items()})
 if walk:
  for a in 'LR':
   q['hair.'+a]=Y(-6)*q['hair.'+a]
   q['hair_tip.'+a]=Y(3.6)*q['hair_tip.'+a]
 return q
def make():
 entries=[]
 for tag,key,size in [('N01',None,1.),('Stand','standing_relax48',.918),('W01','walk1',.918),('W04','walk4',.918),('W07','walk7',.918),('W10','walk10',.918),('W13','walk13',.918),('W19','walk19',.918),('W22','walk22',.918),('W07_original_size','walk7',1.),('W07_mid_size','walk7',.955),('Return',None,1.)]:
  q=target(key) if key else {}
  entries.append(dict(name=tag,key=key,scale=size,q={k:r.as_quat(scalar_first=True).tolist()for k,r in q.items()}))
 (base/'records/control.json').write_text(json.dumps(entries,indent=1))
if __name__=="__main__":make()
