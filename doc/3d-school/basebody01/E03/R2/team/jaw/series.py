from jaw import *
def trial(V):
 fs=sf
 def normal(v):
  a,b,c=v[fs].transpose(1,0,2);n=np.cross(b-a,c-a);S=np.linalg.norm(n,axis=1)
  return n/S[:,None],S
 a,s0=normal(sv);b,s1=normal(V)
 err=np.rad2deg(np.arccos(np.clip((a*b).sum(1),-1,1)))
 print('rot',len(err[err>90]),np.round(np.percentile(err,[99,99.9,100]),3),'area',round(min(s1/s0),3))
 idx=err>90
 if idx.any():
  rc,ac,zc=cylindrical(sv[fs[idx]].mean(1));print('bad range',np.percentile(np.column_stack([rc,abs(ac),zc,zc-H(rc,ac)]),[0,100],axis=0).round(2).tolist())
if __name__=='__main__':
 for a,b in [(67,94),(65,91),(65,89),(64,88),(64,86),(64,85),(65,86)]:
  print(a,b);trial(morph(sharp=.87,start=a,end=b))
