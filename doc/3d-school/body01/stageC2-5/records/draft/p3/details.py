"""Sewn collar, two finished tails, hand-patterned tie and stepped gold clasp."""
from wrap import *
def rank(a):
 return np.minimum(a,TAU-a)
def collar():
 # Folded stand follows the actual throat, cut lower in front.
 s=np.linspace(0,1,593)[:,None];v=np.linspace(0,1,49)[None,:]
 a=.235+s*(TAU-.47);u=rank(a)
 low=912+20*ease(.1,1.71,u)+2*ease(1.65,3.14,u)
 hi=924.2+18*ease(.086,1.5,u)+4*ease(1.6,3.14,u)
 z=low+v*(hi-low)
 r=radius(a,z)
 r=ndi.gaussian_filter(r,(1.8,1.1),mode='nearest')
 ri=r+.97+.30*np.sin(v*np.pi);ro=ri+1.40+.33*G(v-.92,.10)
 slab('stand',around(a,ro,z),around(a,ri,z),0,1,1,steps=4)
 # Outer fall runs continuously around the nape. Each front corner is a
 # separate free point. Pleats converge into the turned edge at the back.
 s=np.linspace(0,1,729)[:,None];v=np.linspace(0,1,83)[None,:]
 a0=.433-.289*v
 a=a0+s*(TAU-2*a0)
 u=np.minimum(s,1-s)*TAU
 hem=895.4+28.5*ease(-.15,.94,u)+3.2*ease(.74,1.63,u)+2.85*ease(1.7,3.16,u)
 hem=hem+.55*np.sin(a*3)
 fold=925.75+16.85*ease(-.078,.99,u)+5.25*ease(1.34,3.10,u)
 z=hem+(fold-hem)*v
 r=ndi.gaussian_filter(radius(a,z),(2.8,1.3),mode='nearest')
 j=(1-ease(.10,.74,u))
 roll=2.15*G(v-.78,.20)+1.55*np.sin(np.pi*v)
 clearance=4.80+3.65*(1-v)**1.9+roll
 clearance=clearance+j*(7.40*ease(.14,.54,v)+.82*(1-v))+1.55*G(u-.53,.24)*G(v-.26,.5)
 clearance-=1.08*G(u-1.12,.45)*G(v-.24,.37)
 ri=r+clearance
 ro=ri+1.54+.34*G(v-.048,.082)+.42*G(v-.946,.095)
 # The narrow free border has a rounded, substantial turn, with a slight concavity across the leaf.
 slab('collar',around(a,ro,z),around(a,ri,z),0,1,1,steps=6)
def ribbon():
 for sign in [-1,1]:
  # Ribbon ends are cut on a bias with an actual V notch.
  u=np.linspace(0,1,97)[:,None];t=np.linspace(0,1,212)[None,:]
  y0=.52+u*11.70
  y1=5.4+(28.2 if sign<0 else 26.4)*u
  zend=754.7+4*u+12.7*np.maximum(0,1-abs((u-.328)/np.where(u<.328,.328,.672)))
  z=(839.2-1.6*u)*(1-t)+zend*t+(1.2 if sign<0 else -.9)*t
  y=sign*((1-t)*y0+y1*t + (.52+1.6*u)*np.sin(t*np.pi*.94)*t)
  mid=105.62-9.9*ease(.19,.92,t)+1.22*np.sin(5.31*t+sign*.47)*t
  sway=1.60*np.sin(3.5*u+t*1.75)*t+.49*np.cos(u*11.2+t)*G(t-.09,.36)
  x=mid+sway+.65*G(u-.14,.078)*t-.54*G(u-.38,.16)*t
  x+=ease(.08,.26,t)*(.76*G(u-.28,.19)*G(t-.22,.40)-1.18*G(u-.45-.23*t,.066)*G(t-.20,.31)+.5*sign*G(t-.42,.27))
  q=np.stack([x,y,z],-1)
  slab('tailR' if sign<0 else 'tailL',q+[.71,0,0],q-[.71,0,0],0,0,1,steps=5,strength=.36)
def brooch():
 # Closed cross-section with a convex face, countersunk channel and rolled rim.
 profile=np.array([[0,107.70],[10,107.70],[13.9,107.67],[15.5,107.86],[16.28,108.31],[16.58,109.25],[16.63,110.1],[16.41,110.88],[15.89,111.58],[15.41,111.96],[14.94,112.11],[14.31,112.02],[13.95,111.53],[13.75,111.20],[13.27,110.73],[12.61,110.52],[11.91,110.49],[11.68,110.68],[11.4,111.37],[10.99,112.45],[9.47,114.11],[7.21,115.34],[4.66,116.08],[2.61,116.43],[0,116.6]])
 t=np.r_[0,np.cumsum(np.linalg.norm(np.diff(profile,axis=0),axis=1))]
 k=np.linspace(0,t[-1],128)
 r,x=CS(t,profile,bc_type=((1,[1.,0.]),(1,[-1.,0.])))(k).T
 # Keep the back plane tangent and even.
 x[k<13]=107.70
 n=248;th=np.linspace(0,TAU,n,endpoint=False)
 pts=np.stack(np.broadcast_arrays(x[1:-1,None],np.cos(th)*r[1:-1,None],842.8+.944*np.sin(th)*r[1:-1,None]),-1)
 vv=np.vstack([np.array([x[0],0,842.8]),pts.reshape(-1,3),[x[-1],0,842.8]])
 ids=np.arange(1,len(vv)-1).reshape(-1,n)
 i=ids[:-1].ravel();j=np.roll(ids[:-1],-1,axis=1).ravel()
 f=np.vstack([np.c_[i,j,j+n],np.c_[i,j+n,i+n],np.c_[np.zeros(n,int),np.roll(ids[0],-1),ids[0]],np.c_[ids[-1],np.roll(ids[-1],-1),np.full(n,len(vv)-1)]])
 center=vv[f].mean(1)
 plane=center[:,1:]-np.array([0,842.8])
 rr=np.linalg.norm(plane/[1,.944],axis=1)
 zone=np.where((rr<11.7)&(center[:,0]>110.),0,np.where((rr>14.15)&(center[:,0]>111),0,1))
 uv=vv[f,1:]-[0,842.8]
 side=(np.cross(vv[f[:,1]]-vv[f[:,0]],vv[f[:,2]]-vv[f[:,0]])[:,0]>0)
 uv[:,:,0]=np.where(side[:,None],.25,.75)+uv[:,:,0]*.0138
 uv[:,:,1]=.5+uv[:,:,1]*.027
 save('gold',vv,f,zone,uv)
if __name__=='__main__':
 from turn import collar,seat
 collar();seat();ribbon();brooch()
