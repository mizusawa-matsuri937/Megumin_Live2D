"""Two finished tails and stepped clasp. Collar and saddle from turn.py."""
from wrap import *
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
