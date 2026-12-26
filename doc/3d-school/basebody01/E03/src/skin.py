"""Continuous regional partition. Weights are evaluated at the original spatial
samples of each layer, with no topology substitution on the body or hands."""
from pathlib import Path
import sys,json,numpy as np
P=Path(__file__).resolve().parents[1]
sys.path.extend(str(P/'team'/f'{i:02}') for i in range(1,12))
import neck,shoulder,arm,hands,spine,legs,feet

def smooth(x,lo,hi):
 u=np.clip((x-lo)/(hi-lo),0,1)
 return u*u*(3-2*u)

def interface(p,side):
 # Shoulder residual multiplies both torso and collar. The upper-arm
 # contribution is in turn split over the elbow and wrist.
 x,y,z=p.T
 torso=spine.weights(p)
 hip=legs.bilateral(p)
 h=hip.pop('pelvis')
 for k in torso:torso[k]*=h
 torso.update(hip)
 sh=shoulder.weights(p,side)
 # At low levels the silhouette is separated. Keep the shorts outside
 # the shoulder field, even at their most lateral control points.
 gate=smooth(z,.735,.770)
 for k in sh:
  if k!='upper_chest':sh[k]*=gate
 sh['upper_chest']=1-(1-sh['upper_chest'])*gate
 prev=sh.pop('upper_chest')
 for k in torso:torso[k]*=prev
 ab=arm.weights(p,side)
 ua=sh.pop('upper_arm.'+side)
 for k in ab:sh[k]=ab[k]*ua
 torso.update(sh)
 n=neck.weights(p)
 prev=n.pop('upper_chest')
 for k in torso:torso[k]*=prev
 torso.update(n)
 return torso

def distal(p,side):
 w=arm.weights(p,side)
 u=w.pop('hand.'+side)
 for n,a in hands.weights(p,side).items():w[n]=u*a
 return w

def partitions(v,kind):
 # The split curves run in open space between limbs at the cut levels.
 x,y,z=v.T
 if kind=='head':
  yield np.arange(len(v),dtype='i'),neck.hair_weights(len(v));return
 if kind=='cuff':
  yield np.arange(len(v),dtype='i'),{'forearm.L':np.ones(len(v))};return
 for side,sm in [('L',y>=0),('R',y<0)]:
  # At z=.73-.755 the proximal limb is above the elbow. At its
  # medial edge, the explicit boundary is kept away from any arm faces.
  outer=((np.abs(y)>.106)&(z>=.71)&(z<.773))|((np.abs(y)>.120)&(z<.71))
  if kind in ('shorts','shirt'):outer[:]=False
  if kind.startswith('glove'):outer[:]=True
  if kind.startswith('shoe'):outer[:]=False
  for mask,func in [(outer,distal),((~outer)&(z>=.143),interface),((~outer)&(z<.143),feet.weights)]:
   ids=np.where(mask&sm)[0].astype('i')
   for start in range(0,len(ids),180000):
    ix=ids[start:start+180000]
    yield ix,func(v[ix].astype('d'),side)

def batches(v,kind):
 for ids,w in partitions(v,kind):
  # Preserve float32 weights rather than compressing dense hand gradients to bytes.
  w={k:np.maximum(a,0).astype('f') for k,a in w.items() if np.max(a)>0}
  total=sum(w.values())
  if np.min(total)<.998 or np.max(total)>1.002:raise ValueError((kind,total.min(),total.max()))
  for k in w:w[k]/=total
  yield ids,w

def summary(v,kind):
 n=np.zeros(len(v),'u1')
 groups={}
 c=np.zeros(len(v),'u1')
 for ids,w in batches(v,kind):
  c[ids]+=1
  for k,a in w.items():
   n[ids]+=(a>0)
   groups[k]=groups.get(k,0)+int(np.count_nonzero(a))
 assert np.all(c==1) and n.min()
 print(kind,len(v),np.bincount(n),len(groups),flush=True)

if __name__=='__main__':
 for k in ['shirt_eval','shorts_eval','gloveL','handL','handR','feet','legs','shoulder','arms']:
  summary(np.load(P/'work'/(k+'.npz'))['v'],k.split('_')[0])
