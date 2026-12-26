import numpy as np
from pathlib import Path
root=Path(__file__).resolve().parents[3]/'work'
def load(name):
 d=np.load(root/(name+'.npz')); v=d['v'].astype('d');f=d['f'];ids=d['ids']
 p=v[f[:,0]]
 m=(p[:,2]>.929)&(p[:,2]<1)&(abs(p[:,1])<.055)&(p[:,0]<.099)&(p[:,0]>-.009)
 return v,f[m],ids
hv,hf,hid=load('head');sv,sf,sid=load('shoulder')
def section(v,f,ang):
 n=np.array([np.cos(ang),np.sin(ang)]);t=n[::-1]*np.array([-1,1])
 xy=v[:,:2]-[.043,0]
 d=xy[:,0]*t[0]+xy[:,1]*t[1]
 rad=xy[:,0]*n[0]+xy[:,1]*n[1]
 e=f[(d[f].max(1)>=0)&(d[f].min(1)<0)]
 e=np.vstack([e[:,[0,1]],e[:,[1,2]],e[:,[2,0]]])
 a,b=e[(d[e[:,0]]<0)&(d[e[:,1]]>=0)].T
 r=-d[a]/(d[b]-d[a])
 xyz=np.stack([rad[a]*(1-r)+rad[b]*r,v[a,2]*(1-r)+v[b,2]*r],1)*1000
 return xyz[(xyz[:,0]>0)&(xyz[:,0]<45)]
if __name__=='__main__':
 print(len(hf),len(sf))
 for a in range(0,181,30):
  h=section(hv,hf,np.radians(a));s=section(sv,sf,np.radians(a));h=h[(h[:,1]<991)]
  data=[]
  for r in range(6,43,2):
   q=h[np.abs(h[:,0]-r)<1];data.append((r,round(float(min(q[:,1])),2))if len(q) else (r,None))
  print(a,'head by radius',data)
  data=[]
  for z in range(934,988,2):
   q=s[np.abs(s[:,1]-z)<1];data.append((z,round(float(max(q[:,0])),2))if len(q)else(z,None))
  print(a,'body by height',data)
