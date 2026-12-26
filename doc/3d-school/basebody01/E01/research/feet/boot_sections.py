from pathlib import Path
import numpy as np
BASE=Path(__file__).resolve().parents[2]
S=np.load(BASE/'work/shell.npz'); V=S['V']; F=S['F'];I=S['I']; m=S['mats']
def geom(mask):
 vidx=np.unique(F[mask])
 remap=np.zeros(len(V),np.int32); remap[vidx]=np.arange(len(vidx))
 return V[vidx],remap[F[mask]],I[mask]
def boot(sign):
 return geom(np.isin(I,[12,16,46]) & (V[F[:,0],1]*sign>0))
def plane(X,f,d=2,h=.1):
 D=X[:,d]-h
 t=D[f]
 g=f[(t.max(1)>=0)&(t.min(1)<0)]
 t=D[g]
 pair=np.column_stack(np.nonzero((t>=0)!=(np.roll(t,-1,axis=1)>=0)))
 a=g[pair[:,0],pair[:,1]]
 b=g[pair[:,0],(pair[:,1]+1)%3]
 xy=X[a]+(X[b]-X[a])*(D[a]/(D[a]-D[b]))[:,None]
 return xy
if __name__=='__main__':
 np.set_printoptions(precision=3,suppress=True)
 for sign in (1,-1):
  print('RL'[sign>0])
  X,f,i=boot(sign)
  X*=1000;X[:,1]*=sign
  print(X.min(0),X.max(0))
  print('z  lowerXY upperXY centerXY spanXY')
  for z in [*range(205,90,-10),95,90,85,80,75,70,65,60,55,50,45,42,40,36,33,30,27,24,21,18,15,12,9,6,3]:
   q=plane(X,f,2,z)[:,:2]
   print(z,q.min(0),q.max(0),.5*(q.min(0)+q.max(0)),np.ptp(q,axis=0))
  print('x lower YZ upperYZ')
  for x in range(-10,112,5):
   q=plane(X,f,0,x)[:,1:]
   q=q[q[:,1]<90]
   r=q[(q[:,1]<50)&(q[:,1]>14)]
   if len(r):print(x,q.min(0),q.max(0),r[:,0].min(),r[:,0].max())
