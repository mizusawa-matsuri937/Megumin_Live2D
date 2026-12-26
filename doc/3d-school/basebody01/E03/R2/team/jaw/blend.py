from series import *
from scipy.sparse import coo_matrix,diags
from scipy.sparse.linalg import spsolve
def _lap():
 m=sf
 v=sv*1000
 K=[]
 for j in range(3):
  i,t,a=np.roll(m,j,axis=1).T
  x=v[i]-v[a];y=v[t]-v[a]
  cj=(x*y).sum(1)/np.linalg.norm(np.cross(x,y),axis=1)
  K.append(coo_matrix((cj,(i,t)),shape=(len(sv),len(sv))).tocsr())
 C=sum(K);C=C+C.T
 L=diags(np.asarray(C.sum(1)).ravel())-C
 tri=v[m]
 A=.33333*np.bincount(m.ravel(),np.repeat(np.linalg.norm(np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0]),axis=1),3),minlength=len(sv))
 return diags(1./np.maximum(A,.00001))@L
L=_lap()
def soften(V,mm):
 r,a,z=cylindrical(sv)
 w=ease(abs(a),44,67)*ease(z,954,968)*ease(z,986,980)*ease(abs(a),99,89)
 # Laplacian of offset. Smooth in the region of fast variation near the ears.
 R=diags(np.ones(len(w))) + mm**2 * diags(w) @ L
 return sv+spsolve(R.tocsc(),V-sv)
def deliver(tag,V):
 new=V.astype('f');u=np.flatnonzero(np.any(new!=sv.astype('f'),axis=1))
 np.savez(path/(tag+'.npz'),ids=sid[u],old=sv[u].astype('f'),new=new[u],delta=new[u]-sv[u].astype('f'))
 print(tag,len(u))
if __name__=='__main__':
 for a,b in [(67,94),(65,91),(64,90)]:
  for width in [.4,.6,.8,1.0]:
   VV=soften(morph(sharp=.87,start=a,end=b),width)
   print(a,b,width);trial(VV)
