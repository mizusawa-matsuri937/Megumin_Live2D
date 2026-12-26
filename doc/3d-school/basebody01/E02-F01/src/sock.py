"""Fit the ankle sleeve to the new cross sections. The lower shoe joint and all shoe parts remain fixed."""
import numpy as np
from pathlib import Path
def resock(v,s):
 r=v.astype(float)*[1000,1000*s,1000]-[0,66.7 if s==1 else 67.4,18];x,y,z=r.T
 k=np.load(Path(__file__).resolve().parents[1]/'records/sock.npz')
 off=np.stack([np.interp(z,k['z'],col)for col in k['delta'].T],1)
 x+=off[:,0]+off[:,2]*(x-off[:,4]);y+=off[:,1]+off[:,3]*(y-off[:,5])
 return ((r+[0,66.7 if s==1 else 67.4,18])*[.001,.001*s,.001]).astype('f')
if __name__=='__main__':
 from geometry import *
 z=np.arange(30.,134.,.5);g=base[0];v=local(g['v']);k=local(np.load(W/'fitL.npz')['v'])
 cols=[0,1,3,4]
 a=section(v,g['f'],z)[:,cols];b=section(k,g['f'],z)[:,cols]
 mid=(a[:,:2]+a[:,2:])*.5;mid2=(b[:,:2]+b[:,2:])*.5;d=a[:,2:]-a[:,:2];d2=b[:,2:]-b[:,:2]
 gain=ease(z,47.,73.)[:,None]
 dr=smooth(np.c_[mid2-mid,(d2-d+.6)/(d+3)],4.)
 delta=np.c_[dr*gain,mid]
 np.savez(P/'records/sock.npz',delta=delta,z=z)
