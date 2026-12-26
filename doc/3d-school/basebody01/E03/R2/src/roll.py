# Foot roll tied to heel strike in Tripo's walk, without elongating either leg.
import numpy as np
import sys
from scipy.optimize import brentq
from scipy.spatial.transform import Rotation as R
from pathlib import Path
from functools import lru_cache
P=Path(__file__).resolve().parents[2]
sys.path.extend(str(P/'team'/n)for n in ('03','09'))
from local import dual
from fixtures import read,transfer
import feet
Y=lambda t:R.from_rotvec([0,t,0],degrees=True)
@lru_cache(None)
def sole(a):
 d=read('shoe'+a+'3_eval');d.control=read('shoe'+a+'3')
 w=transfer(d,feet._field(d.control.v.astype('d')))
 active=d.v[:,2]<.023
 return d.v[active].astype(float),w[active]
def adjust(k,q,fk):
 if k not in ['walk7','walk22']:return
 a,b=('L','R') if k=='walk7' else ('R','L')
 # Keep a planted forefoot under the rear ankle as the forward heel descends.
 def zmin(s):
  tr=fk(q,np.zeros(3));v,w=sole(s)
  return float(dual(v,w,np.stack([tr[n+'.'+s]for n in ['shin','foot','ball','toes']]))[:,2].min())
 def rotate(s,t):
  delta=q['shin.'+s].inv()*Y(t)*q['shin.'+s]
  q['thigh.'+s]=q['thigh.'+s]*Y(t)
  q['foot.'+s]=delta.inv()*q['foot.'+s]
 tr=fk(q,np.zeros(3))
 for s,t in ((a,13.),(b,-7.)):
  q['foot.'+s]=R.from_matrix(tr['shin.'+s][:3,:3]).inv()*Y(t)*R.from_euler('z',3.5 if s=='L' else -3.5,degrees=True)
 q['ball.'+a]=Y(-9.5);q['toes.'+a]=Y(-3.5)
 # Two contact samples only. Preserve the step's stance width.
 bias=(zmin(b)-zmin(a))/.005
 rotate(a,bias*.46)
 target=zmin(a)
 start=q.copy()
 def e(t):
  q.update(start);rotate(b,t)
  return zmin(b)-target
 u=brentq(e,-7,7,xtol=1.e-7);e(u)
 print(k,bias*.46,u,zmin(a),zmin(b))
