"""F01. Register H3.5, project onto continuous K, then fit measured silhouettes in common BU."""
from geometry import *
from cloud import align
from scipy.interpolate import PchipInterpolator
import sys
S=.25
def curve(x,xp,yp):
 return PchipInterpolator(xp,yp)(np.clip(x,xp[0],xp[-1]))
def grid(x,xp,yp):return np.stack([np.interp(x,xp,y)for y in yp.T],1)
def ref(name,z):
 offset,y0,sg={'front':(278.5,799.5,1),'back':(283.5,797.5,-1),'inner':(96.5,794.5,1)}[name]
 t=source[name+'_row'].astype(float);t[:,1]+=1
 r=grid(y0-z/S-.5,np.arange(35,794),smooth(t[35:794],3.25))
 return ((r[:,::sg]-offset)*sg)*S
def profile(z):
 x=ref('inner',z);y=(ref('front',z)+ref('back',z))*.5
 return np.c_[x,y]
def rowfit(v,f,cloud=False):
 zz=np.arange(1,189,.33);x,y,z=v.T
 if cloud:
  idx=np.clip(np.rint((z-zz[0])/.33).astype('i'),0,len(zz)-1);lo=np.full((len(zz),2),np.inf);hi=-lo
  np.minimum.at(lo,idx,v[:,:2]);np.maximum.at(hi,idx,v[:,:2]);m=np.c_[lo[:,0],hi[:,0],lo[:,1],hi[:,1]]
 else:m=section(v,f,zz)[:,[0,3,1,4]]
 m=smooth(m,2.55);t=profile(zz)
 loc=grid(z,zz,m);target=grid(z,zz,t)
 frac=(v[:,:2]-loc[:,::2])/np.maximum(loc[:,1::2]-loc[:,::2],1)
 delta=target-loc
 # The dorsal height below the neck of the ankle is matched by column, not by rows.
 sx,sy=frac.T;heel=1-ease(x,0,32)
 dx=delta[:,0]*heel+delta[:,1]*(1-heel)
 dx=(1-sx)*delta[:,0]+sx*delta[:,1]
 dx=dx*ease(z,26,46)+(1-ease(z,26,46))*(delta[:,0]*heel*ease(z,1,8))
 dy=(1-sy)*delta[:,2]+sy*delta[:,3]
 fade=1-ease(z,178,266)
 u=v.copy();u[:,:2]+=np.c_[dx,dy*ease(z,10,27)]*fade[:,None]
 return u
def length(v,cloud=False):
 u=v.copy();x,y,z=u.T.copy()
 if cloud:
  u[:,0]-=ease(x,35,101)*2.1
  u[:,1]+=ease(x,68,97)*.58
  u[:,2]-=.75*ease(y,3,15)*(1-ease(z,2,9))*ease(x,50,84)
 else:
  u[:,0]+=ease(x,68,95)*curve(y,[-17,-12,-3,5,12,18,24],[-1.0,-.95,.9,2.6,1.8,.2,.2])
  u[:,1]=y+curve(y,[-35,-23,-20,-14,-7.5,1.55,9.45,16.28,22.2,30],[3.1,2.2,1.45,.72,.97,.86,.40,-.15,-1.15,-2.9])*ease(x,16,76)
  u[:,2]+=ease(x,29,60)*(1-ease(x,70,99))*ease(z,1,15)*4.6
  u[:,1]+=(.04*y-1.0)*ease(x,-2,15)*(1-ease(x,24,56))*(1-ease(z,14,24))
 return u
def sole(x):
 # Heel and first/last metatarsal contact, gentle plantar arch. Trim the paper's grey grounding shadow.
 return curve(x,[-8,-4,0,5,10,17,21,26,30,37,45,51,56,62,68,74,78,82,84,88,93,97,99,101,103],[7,2.3,.68,.07,0,0,.17,1.71,2.75,3.27,3.06,2.55,1.52,.25,0,0,.23,1.15,1.2,.39,0,.04,.54,2.1,4.2])
def top(x):
 return curve(x,[25,30,33,37,42,48,55,62,68,75,81,86,90,94,98,100,101.5,103],[53,44.3,41.6,38.5,35.7,32.3,28.3,24.25,20.8,17.5,15.06,13.8,12.8,11.15,9.66,9.22,7.52,5])
def vertical(v,f,cloud=False,fraction=1.):
 x,y,z=v.T
 xx=np.arange(-4,101,.28)
 if cloud:
  ii=np.rint((x-xx[0])/.28).astype('i');valid=(ii>=0)&(ii<len(xx))&(z<54)
  lo=np.full(len(xx),np.inf);hi=-lo;np.minimum.at(lo,ii[valid],z[valid]);np.maximum.at(hi,ii[valid],z[valid])
 else:
  f=f[np.all(z[f]<61,1)];lo,hi=section(v,f,xx,0)[:,[2,5]].T
 a,b=np.interp(x,xx,smooth(lo,3)),np.interp(x,xx,smooth(hi,3))
 low=(sole(x)-a)*ease(x,-6,1)*(1-ease(x,98.5,102))
 up=(top(x)-b)*ease(x,30,40)*(1-ease(x,97,102))
 fill=ease(z,a,np.minimum(b,22))
 u=v.copy();u[:,2]+=fraction*((1-fill)*low+fill*up)*(1-ease(z,37,49))
 return u
def toes(g):
 p=g['parent']
 return [np.unique(g['f'][(p>=648+92*i)&(p<740+92*i)])for i in range(5)]
def transfer(k,v,f,A):
 tree=cKDTree(v,balanced_tree=False,compact_nodes=False);ds=[]
 z=k[:,2];x=k[:,0]
 gate=(1-ease(z,171,204))*(.62+.38*ease(z,17,48))*(1-.47*ease(x,69,89))
 init=k.copy()
 for it in range(9):
  d,j=tree.query(k,k=12,workers=5)
  ds.append(np.percentile(d[z<185,0],[50,90,99]).tolist())
  n=norms(k,f);off=np.sum((v[j].mean(1)-k)*n,axis=1)
  # Robust, regularised point-plane fitting. Preserve the interdigital webs and original edge flow.
  dn=n*np.clip(off,-2.,2.)[:,None]
  dn=.12*dn+.88*relax(dn,A,5 if it<6 else 3)
  k+=gate[:,None]*dn*.78
  k+=.22*(relax(k-init,A,2)-(k-init))
  k+=((A@k)-k)*(.052*gate[:,None])
 print('Tripo nearest distance start/end',np.round(ds[0],3),np.round(ds[-1],3),flush=True)
 return k,ds
def nailfield(v,g):
 nail=np.zeros_like(v);n=norms(v,g['f']);u=v.copy()
 for i,ids in enumerate(toes(g)):
  x,y,z=v[ids].T
  tip=v[ids[x.argmax()]];delta=tip[0]-x
  w=[3.67,2.09,1.92,1.65,1.37][i];l=[2.33,1.69,1.57,1.37,1.16][i]
  cy=np.median(y[delta<.72]);h=cy+(.45 if i==0 else -.05)-delta*[.095,.065,.065,.07,.04][i]
  nn=n[ids]
  # Tangent coordinate over the distal dome, keeping a soft rim and a narrow free edge.
  y0=(y-h)/w
  ax=(delta-.84*l-.63)/l
  r=(abs(y0)**3.2+abs(ax)**3.2)**(1/3.2)
  gate=ease(nn[:,2],.22,.62)*ease(z,3.4,5.18)
  plate=(1-ease(r,.80,1.09))*gate
  groove=np.exp(-((r-1.04)/.15)**2)*gate
  lip=np.exp(-((ax+.74)/.21)**2)*plate
  nail[ids]=np.stack([plate,groove*.74,lip*.83],1)
  u[ids]+=nn*(.095*plate-.027*groove+.014*lip)[:,None]
 return u,nail
def finalize(v,g,A):
 a=v.copy();x,y,z=v.T
 for i,ids in enumerate(toes(g)):
  b=v[ids];tip=b[:,0].max();w=ease(x[ids]-tip,-13,-4)
  center=np.mean(y[ids[x[ids]>tip-1]])
  shift=([-12.52,-2.12,5.46,12.33,18.03][i]-center)
  dx=[100.6,101.4,99.3,93.85,86.4][i]-tip
  a[ids,0]+=dx*w;a[ids,1]+=shift*w
  h=b[x[ids]>tip-7,2].min()
  a[ids,2]+=([.0,.0,.12,.55,1.12][i]-h)*w
 b=v+relax(a-v,A,4)
 b+=relax((A@b-b),A,3)*(.75*(1-ease(b[:,2],145,200)))[:,None]
 b=vertical(b,g['f'],fraction=.56)
 b=rowfit(b,g['f'])
 b=v+relax(b-v,A,3)
 # The plane is defined in world BU, shared with the E02 insole. No hard cropping.
 b[:,2]=np.where(b[:,2]<.47,np.maximum(0,b[:,2]+.02)**2/.49,b[:,2])
 return b
def finishform(v,b,g,A):
 # Distribute displacement on the original quad flow. Suppress high frequency striations from the scan.
 x,y,z=v.T;weight=(1-ease(z,160,258))
 a=relax(b-v,A,18);h=relax(b-v,A,48)
 w=(.42+.56*(1-ease(x,47,72)))*(1-ease(z,14,26))
 b=v+((1-w[:,None])*a+w[:,None]*h)*weight[:,None]
 # Preserve continuity at each toe web while shortening the free portion of the lesser toes.
 q=b.copy()
 for i,ids in enumerate(toes(g)):
  t=b[ids];mx=t[:,0].max();u=mx-t[:,0];blend=1-ease(u,5.,[13,13,13,11.5,10][i])
  cx=[100.6,101.36,98.94,93.82,86.52][i]
  center=[-12.51,-2.05,5.51,12.40,18.15][i]
  soft=t[u<6.1];lo,hi=np.min(soft[:,1:],0),np.max(soft[:,1:],0)
  radius=[6.27,3.78,3.43,3.07,2.59][i]
  t0=[0.,0.,.19,.46,1.35][i];height=[10.11,8.64,8.36,7.96,7.42][i]
  yy=(t[:,1]-(lo[0]+hi[0])*.5)*2*radius/(hi[0]-lo[0])+center
  zz=(t[:,2]-lo[1])*(height-t0)/(hi[1]-lo[1])+t0
  q[ids]+=blend[:,None]*np.stack([np.full(len(t),cx-mx),yy-t[:,1],zz-t[:,2]],1)
 b+=relax(q-b,A,3)
 # Fall off gently over the root. Stabilize a fair toe arc and a rounded heel.
 for _ in range(4):
  w=(.19+.23*ease(x,57,75))*(1-ease(z,23,55))
  b+=w[:,None]*((A@b)-b)
 j=vertical(b,g['f'],fraction=.95)
 j=rowfit(j,g['f'])
 b+=relax(j-b,A,9)*(1-ease(z,173,249))[:,None]
 b[:,2]=np.where(b[:,2]<.57,np.maximum(0,b[:,2]-.03)**2/.54,b[:,2])
 b[v[:,2]>263]=v[v[:,2]>263]
 return b
def export(k,nail,g):
 r=local(base[1]['v'],-1);v=local(g['v'])
 d,link=cKDTree(v).query(r)
 print('Correspondence max',d[r[:,2]<265].max())
 for name,q,s,h,t in [('L',g,1,k,nail),('R',base[1],-1,r+(k-v)[link],nail[link])]:
  out=world(h,s);sel=h[:,2]>=266;out[sel]=q['v'][sel];out[h[:,2]<.001,2]=.018
  assert np.max(abs(out[q['v'][:,2]>.300]-q['v'][q['v'][:,2]>.300]))==0
  np.savez(W/f'fit{name}.npz',v=out,nail=t.astype('f'))
def main():
 g=base[0];v=local(g['v']);f=g['f'];A=adjacency(v,g['q'])
 raw,rf=align();cloud=length(raw.astype(float),True);cloud=rowfit(cloud,None,True);cloud=vertical(cloud,None,True)
 k=length(v);k=rowfit(k,f);k=vertical(k,f)
 if 'reuse'in sys.argv and (W/'projection.npz').exists():
  snap=np.load(W/'projection.npz');k=snap['k'];ds=snap['ds'].tolist()
 else:
  k,ds=transfer(k,cloud,f,A);np.savez(W/'projection.npz',k=k,ds=ds)
 k=finalize(k,g,A);k=finishform(v,k,g,A)
 k,nail=nailfield(k,g);export(k,nail,g)
 print('Fit range',k[k[:,2]<38].min(0),k[k[:,2]<38].max(0))
 print('Digit ends')
 for ids in toes(g):
  b=k[ids];print(b[np.argmax(b[:,0])].round(2),b[b[:,0]>b[:,0].max()-7].min(0).round(2),b[b[:,0]>b[:,0].max()-7].max(0).round(2))
 (P/'records/projection.json').write_text(json.dumps(dict(quantiles=[.5,.9,.99],unit_BU=.001,H35_points=len(cloud),tripo_distances=ds),indent=2)+'\n')
if __name__=='__main__':main()
