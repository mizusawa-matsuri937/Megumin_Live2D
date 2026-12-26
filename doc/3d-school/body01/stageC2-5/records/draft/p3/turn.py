"""Continuous turned collar. One closed interval follows the neck band,
the softly rounded spine and both of the downturned leaves."""
from wrap import *
def collar():
 s=np.linspace(0,1,729)[:,None];u=np.minimum(s,1-s)*TAU
 fold=925.0+16.75*ease(.02,1.02,u)+4.1*ease(1.41,3.09,u)
 ah=.197+s*(TAU-.394)
 v=np.linspace(0,1,43)[None,:]
 zd=(914.35+16.55*ease(.0,1.59,u)+3.8*ease(1.6,3.15,u))*(1-v)+fold*v
 az=ah+(1-v)*.054*(1.-2*s)
 r0=ndi.gaussian_filter(radius(az,zd),(2.2,1.25),mode='nearest')+1.18
 last=r0[:,-1:]
 st=around(az,r0,zd);st2=around(az,r0+1.41,zd)
 # A 180-degree turnover binds the two surfaces together at the neckline.
 j=G(u,.65)
 gap=5.95+5.12*j
 mid=last+gap*.50
 a=np.linspace(0,np.pi,19)[None,1:-1]
 f=around(ah,mid-.5*gap*np.cos(a),fold+.50*gap*np.sin(a))
 b=around(ah,mid-(.5*gap-1.41)*np.cos(a),fold+(.5*gap-1.41)*np.sin(a))
 t=np.linspace(0,1,115)[None,:]
 tip=896.05+18.00*ease(-.085,.81,u)+9.7*ease(.27,1.60,u)+3.35*ease(1.45,3.14,u)
 tip=tip+.52*np.sin(3*ah)
 z=fold+(tip-fold)*t
 fl=.197+.225*t
 angle=fl+s*(TAU-2*fl)
 rad=radius(angle,z)
 rs=ndi.gaussian_filter(rad,(10,3.6),mode='nearest')
 loc=ndi.gaussian_filter(rad,(2.5,2.4),mode='nearest')
 rs=soft_max(rs,loc-1.05,1.8)
 rs=ndi.gaussian_filter(rs,(4.,1.),mode='nearest')
 floor=3.4+4.75*G(u,.50)+.9*G(t-.75,.30)
 rise=(gap+1.18-floor)*(1-ease(0,1,t))+floor
 rise+=G(t-.39,.235)*2.83*G(u,.46)+.96*np.sin(t*np.pi)
 rise+=1.31*G(u-.70,.28)*np.sin(np.pi*t)
 rr=rs+rise+(last+gap-rs[:,0:1]-rise[:,0:1])*G(t,.16)
 rr=ndi.gaussian_filter(rr,(7.5,1.05),mode='nearest')
 rr+=(last+gap-rr[:,:1])*G(t,.085)
 fin=around(angle,rr,z);back=around(angle,rr-1.41,z)
 V=np.concatenate((st,f,fin),axis=1);T=np.concatenate((st2,b,back),axis=1)
 zone=np.zeros((V.shape[0]-1,V.shape[1]-1),dtype='u1');zone[:,:39]=1
 slab('collar',V,T,zone,1,0,steps=5)
 # Neck ribbon, inside the folded collar. Both wings disappear beneath its points.
 u=np.linspace(-1,1,101)[:,None];v=np.linspace(0,1,64)[None,:]
 y=6.10*u*(.84+.16*v)
 z=911.5+12.1*v+u**2*1.85
 rear=front(y,z)+.52
 face=rear+1.60+.24*np.cos(4*u)
 slab('stand',np.stack([face,y,z],-1),np.stack([rear,y,z],-1),0,0,0,steps=5)
def seat():
 # A low cast saddle behind the domed clasp. The tails pass below it.
 u=np.linspace(-1,1,133)[:,None];v=np.linspace(-1,1,69)[None,:]
 y=11.83*u*(1-.19*np.abs(v)**5);z=846.04+6.29*v*(1-.19*u**6)
 # relieved at the gather, rear face covers both inward-turning ends
 back=101.84+.18*v+.23*u*u
 face=107.56-.10*u*u+.0*v
 slab('seat',np.stack([face,y,z],-1),np.stack([back,y,z],-1),1,1,1,steps=13,strength=.51)
if __name__=='__main__':collar();seat()
