"""Narrow charcoal facing inside the braid, attached along the turned edge of the cape."""
from wrap import *
def bind():
 d=np.load(out/'cord_path.npz')
 p=d['p'][:,None]*1000;dn=d['out'][:,None]
 t=np.linspace(0,1,36)[None,:]
 end=np.minimum(np.arange(len(p)),np.arange(len(p))[::-1])[:,None]
 top=5.28
 a=abs(p[:,:,1])
 top+=3.30*ease(136.,142.,a)
 h=top+.88+1.62*ease(96,134,a)
 u=top-h*(1-t)*(.30+.70*ease(0,18,end))
 depth=4.325-.84*ease(2.7,5.38,u)
 depth+=ease(127.,136.,a)*(2.26*ease(.4,5.47,u)+1.16*ease(4.96,7.46,u))
 depth+=.055*np.cos(t*np.pi*2)
 q=p-dn*depth[:,:,None]+np.stack([0*u,0*u,u],-1)
 w=.76+.14*G(t-.095,.12)
 slab('binding',q,q-dn*w[:,:,None],0,0,0,steps=6)
if __name__=='__main__':bind()
