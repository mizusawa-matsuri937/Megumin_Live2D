import numpy as np
from localqa import angles
def check(large=False):
 A,V,F=angles()
 pos=V[F];p=pos[:,2]-pos[:,0];q=pos[:,3]-pos[:,1]
 norms=np.cross(p,q)
 norms/=np.linalg.norm(norms,axis=1)[:,None]
 n=np.cross(np.roll(pos,-1,axis=1)-pos,np.roll(pos,1,axis=1)-pos)
 rel=np.sum(n*norms[:,None,:],axis=2)/np.linalg.norm(n,axis=2)
 for k in rel.min(1).argsort()[:8]:
  print(k,F[k],rel[k].round(2))
  if large:print(pos[k].round(2))
 return np.where(rel<.01)[0]
if __name__=='__main__':check(True)
