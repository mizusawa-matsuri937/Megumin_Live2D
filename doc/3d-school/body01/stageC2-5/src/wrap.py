"""Cloth panels, laid around the measured C01 shoulder envelope; distances milli-BU."""
from fields import *
from scipy import sparse
TAU=np.pi*2
def save(key,v,f,zone,uv=None):
 v=np.asarray(v)*.001;f=np.asarray(f,dtype='i');zone=np.asarray(zone,'u1')
 vol=np.einsum('ij,ij->',v[f[:,0]],np.cross(v[f[:,1]],v[f[:,2]]))/6
 if vol<0:
  f=f[:,::-1]
  if uv is not None:uv=uv[:,::-1]
 args=dict(verts=v.astype('f'),faces=f,zone=zone)
 if uv is not None:args['uv']=uv.astype('f')
 a,b,c=v[f.T];a=np.linalg.norm(np.cross(a-b,a-c),axis=1)
 assert len(zone)==len(f) and a.min()>1e-16,(key,a.min())
 print(key,len(v),len(f),'volume',round(abs(vol)*1e9,3),'min area x2',a.min())
 np.savez_compressed(out/(key+'.npz'),**args)
def slab(key,front,inside,facezone=0,reverse=1,edge=1,steps=4,strength=.40):
 # Structured woven sheet. Outer, inner and rim get independent UV islands.
 m,n,_=front.shape;N=m*n
 k=np.arange(N).reshape(m,n)
 a=k[:-1,:-1].ravel();b=a+n;c=b+1;d=a+1
 q=np.vstack((np.c_[a,b,c],np.c_[a,c,d]))
 boundary=np.r_[k[:-1,0],k[-1,:-1],k[:0:-1,-1],k[0,:0:-1]]
 i=boundary;j=np.roll(i,-1)
 e=np.vstack([np.c_[i,j+N,j],np.c_[i,i+N,j+N]])
 f=np.vstack((q,q[:,::-1]+N,e))
 z=np.broadcast_to(facezone,(m-1,n-1)).ravel()
 zone=np.r_[z,z,np.full(len(q),reverse),np.full(len(e),edge)]
 v=np.vstack((front.reshape(-1,3),inside.reshape(-1,3)))
 if steps:
  w=np.vstack([f[:,[0,1]],f[:,[2,0]],f[:,[1,2]]])
  A=sparse.csr_matrix((np.ones(len(w)),w.T),shape=(len(v),len(v)))
  A=sparse.diags(1/(A@np.ones(len(v))))@A
  for _ in range(steps):v+=strength*(A@v-v)
 u=np.c_[k.flatten()//n/(m-1),k.flatten()%n/(n-1)]
 s=np.linspace(.009,.991,len(i)+1)
 u0=np.c_[s,s*0+.009];u1=np.c_[s,s*0+.054]
 uv=np.concatenate([u[q]*[.474,.911]+[.012,.075],u[q[:,::-1]]*[-.474,.911]+[.988,.075],
  np.stack([u0[:-1],u1[1:],u0[1:]],axis=1),np.stack([u0[:-1],u1[:-1],u1[1:]],axis=1)])
 save(key,v,f,zone,uv)
def around(a,r,z):
 return np.stack(np.broadcast_arrays(33+np.cos(a)*r,np.sin(a)*r,z),axis=-1)
def wrap():
 # Nonuniform polar angular resolution, arc paced on an ellipse.
 q=np.linspace(.038,TAU-.038,1217)[:,None]
 a=np.unwrap(np.arctan2(132*np.sin(q),63*np.cos(q)),axis=0)
 x=np.abs(np.sin(q));u=np.minimum(q,TAU-q);back=ease(.45,2.8,u)
 bot=834.75-28.4*(x*x+.0004)**.79 +1.7*np.sin(q*3+.22)-1.1*back
 top=855.8+10.4*ease(.016,.38,u)-13*x**2+2.85*back+.68*np.sin(7*q-.72)
 v=np.linspace(0,1,117)[None,:]
 z=bot+(top-bot)*v
 def ell(rx,ry):
  return 1/np.hypot(np.cos(a)/rx,np.sin(a)/ry)
 base=(1-v)*ell(61.0+1.9*back,141.0)+v*ell(54.4+1.2*back,124.9)
 # Anatomical clearance for underlying clothing, tie and turned upper edges.
 rad=radius(a,z)
 expo=G(u,.236)
 rad=ndi.gaussian_filter(rad,(4,3),mode='nearest')
 base=soft_max(base,rad+2.35+1.25*x+6.0*expo,2.8)
 base=ndi.gaussian_filter(base,(4,2),mode='nearest')
 # Gather and rolled underfold. The curved crease splits away from the central brooch.
 b=.29+.25*np.exp(-u/.33)+.084*np.sin(4*q+1)-.14*G(u,.10)
 c=.61+.11*np.sin(5*q-.55)-.10*x
 roll=G(v-b+.126,.153)
 upper=G(v-c-.094,.242)
 trench=G(v-b,.049)
 collect=G(u,.71)
 crest=G(v-(.56+.33*ease(.0,.60,u)),.066)
 scale=np.minimum((top-bot)/38.,1.16)
 rel=(2.0+3.7*roll+2.32*upper-1.23*trench+1.63*collect*crest+1.3*G(v-.925,.134))*scale
 rel+=.97*G(v-.08,.07)+.35*np.sin(9*q+3*v)+.95*G(u,.25)*np.cos(v*4.2*np.pi-.8)
 rel+=.69*np.sin(6*q-1.6+v)*x+.67*G(u-2.7,.55)*np.cos(v*10+6*q)
 rel=np.maximum(rel,.47)
 # Blend out tiny fluctuations, edge remains a physical rolled transition.
 front_r=base+2.0+rel
 inner_r=base+.18*rel
 front_r=ndi.gaussian_filter(front_r,(3,1),mode='nearest')
 front_r+=ease(.04,.19,v)*(.65+2.85*G(v-b+.085,.103)+2.24*G(v-c-.04,.162)-1.64*G(v-b,.060) + 2.35*G(u-.39,.32)*np.cos(14*v+u*4)*G(v-.50,.34)) * (1-.91*G(u,.18))
 front_r=np.maximum(front_r,inner_r+1.69)
 outer=around(a,front_r,z);inner=around(a,inner_r,z+.6*(.5-v))
 slab('mantle',outer,inner,0,1,1,steps=9,strength=.46)
 # Chord is directly below rolled hem and just forward of it.
 r0=front_r[:,0];z0=bot[:,0]-5.94
 arc=a[:,0]
 base0=radius(arc,z0)
 limit=ndi.maximum_filter1d(base0,size=15,mode='nearest')
 r0=soft_max(r0-.15,limit+6.20,2.7)
 r0=ndi.gaussian_filter1d(r0,9,mode='nearest')
 p=around(arc,r0,z0)
 tan=np.gradient(p,axis=0);normal=np.c_[tan[:,1],-tan[:,0],tan[:,0]*0]
 normal/=np.linalg.norm(normal,axis=1)[:,None]
 i=np.r_[np.arange(5,len(p)-5)]
 print('cord min clearance rad',np.min(r0-base0),'start',p[i[0]],'end',p[i[-1]],'range',np.ptp(p,axis=0))
 np.savez(out/'cord_path.npz',p=p[i]*.001,out=normal[i])
if __name__=='__main__':wrap()
