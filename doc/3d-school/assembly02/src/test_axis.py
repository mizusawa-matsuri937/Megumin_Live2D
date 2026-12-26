from fit import *
import sys
sys.path.insert(0,str(A.parent/'assembly01/research/collision'))
from geom import Mesh
def compact(v,f):
 used=np.zeros(len(v),bool);used[f]=True;return Mesh(v[used],(np.cumsum(used)-1)[f])
d=np.load(W/'head.npz');v=d['v'];f=d['f'];a=v[f[:,0]];x,y,z=a.T
r=compact(v,f[(z<.52)&(x<.03)&(abs(y)<.125)&(np.load(W/'head_hair.npy')>.5)])
d=np.load(W/'body07.npz');c=Mesh(d['v'],d['f'])
d=np.load(W/'body01.npz');b=compact(d['v'],d['f'][d['mat']==22])
for px in [.028,.030,.032,.034,.036,.038,.040]:
 for pz in [.951,.953,.955,.957,.959,.961]:
  PARAM['test']=(px,pz,.205,0)
  r.pose(transform('test'));q=r.check(c);w=r.check(b)
  print(px,pz,'collar:',q['contacts'],round(q['distance_BU'],6),'neck:',w['contacts'],round(w['distance_BU'],7),np.round(q['point_a'],5))
