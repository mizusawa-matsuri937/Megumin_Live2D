import numpy as np,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'src'))
from feet import foot
def angles():
 V,F=foot(1);V=np.array(V)*1e3;V[:,1]-=66.7;F=np.array(F)
 x=V[F]
 n=np.cross(x[:,2]-x[:,0],x[:,3]-x[:,1])
 n/=np.linalg.norm(n,axis=1)[:,None]
 D={};P=[]
 for i,a in enumerate(F):
  for j in range(4):
   edge=(int(a[j-1]),int(a[j]))
   if edge[::-1] in D:
    k=D[edge[::-1]]
    P.append((float(np.degrees(np.arccos(n[i]@n[k]))),edge,i,k))
   D[edge]=i
 return sorted(P,reverse=True),V,F
if __name__=='__main__':
 A,V,F=angles()
 np.set_printoptions(precision=3)
 for a,ij,i,k in A[:12]:
  print(round(a,2),ij,i,k,F[i],F[k])
  if a>104:
   print(V[F[i]]);print(V[F[k]])
