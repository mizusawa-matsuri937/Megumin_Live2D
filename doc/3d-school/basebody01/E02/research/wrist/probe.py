import numpy as np
from pathlib import Path
D=Path(__file__).resolve().parent
E=D.parents[1]
h=np.load(E.parent/'E01/work/hand.npz')
p=h['H'];f=h['HF']
m=h['L'].astype(float);s=np.linalg.norm(m[:3,2])
d=(p[:,2].max()-p[:,2])*s
mask=(d>.030)&(d<.042)
sel=mask[f].any(1)
r,idx=np.unique(p[f[sel]].reshape(-1,3),axis=0,return_inverse=True)
f=idx.reshape(-1,3)
z=(p[:,2].max()-r[:,2])*s
xy=r[:,:2]*s
c=(xy.min(0)+xy.max(0))*.5
phi=np.arctan2(xy[:,1]-c[1],xy[:,0]-c[0])
def stats(cut,method,minangle=.00015):
 sel=(z[f].min(1)>cut-.00036)&(z[f].max(1)<cut+.00036)
 sub=f[sel]
 mask=method(z[sub],axis=1)>=cut
 # all oriented edges with transitions
 e=np.stack((sub,np.roll(sub,-1,axis=1)),axis=-1)
 keys=np.sort(e,axis=2)
 k=keys[:,:,0].astype('i8')*len(r)+keys[:,:,1]
 a=k[~mask].ravel();b=k[mask].ravel()
 bound=e[mask][np.isin(b,a).reshape(-1,3)]
 if np.unique(bound).size!=len(bound): return False
 theta=(phi[bound[:,1]]-phi[bound[:,0]]+np.pi)%(2*np.pi)-np.pi
 theta*=np.sign(theta.sum())
 edge=np.linalg.norm((r[bound[:,1]]-r[bound[:,0]])*s,axis=1)
 angles=np.arctan2(z[bound[:,1]]-z[bound[:,0]],theta*.013)
 return [len(bound),round(float(theta.sum()),3),(theta<minangle).sum(),np.round(theta.min(),5), np.round(theta.max(),5), round(np.degrees(abs(angles)).max()),round(np.quantile(abs(angles),.95)*180/np.pi),round(np.ptp(z[bound])*1e6,1),int(min(edge)*1e6)]
for cut in np.arange(.03720,.03791,.00005):
 print('cut',round(cut,7))
 for meth in [np.min,np.max,np.mean]:
  print(meth.__name__,stats(cut,meth))
