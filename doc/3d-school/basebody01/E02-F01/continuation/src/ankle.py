"""Optional smooth medial ankle relief. Never increase the maximum cross-section."""
import numpy as np
from combine import mix,P,W
def ease(x,a,b):
    u=np.clip((x-a)/(b-a),0,1)
    return u**3*(u*(u*6-15)+10)
def edit(side):
    s=1 if side=='L' else -1
    p=np.load(P/'work'/('reopen'+side+'.npz'))['v']
    x,y,z=(p.astype('d')*[1000,1000*s,1000]-[0,66.7 if s>0 else 67.4,18]).T
    gate=ease(-y,6.2,11.6)*ease(z,29,39)*ease(z,67,55)*ease(x,3,10)*ease(x,29,21)
    def hill(a,b,r,t):return np.exp(-((x-a)/r)**2-((z-b)/t)**2)
    dy=(.49*hill(10.,45.,5.1,10.)+.28*hill(19.5,39.,9.3,7.0)+.23*hill(23.,48.,4.4,11.))*gate
    out=np.zeros_like(p)
    out[:,1]=s*.001*dy
    return out
if __name__=='__main__':
    np.savez_compressed(W/'ankle.npz',**{k:edit(k)for k in 'LR'})
    mix('profile','refine','outline','nail',extra='ankle')
