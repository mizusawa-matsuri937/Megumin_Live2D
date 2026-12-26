"""With local N01 data, slice compressed poses for a drawing. No image source."""
from head import *
def section(v,f,z):
    h=v[:,2]
    active=(h>z)[f]
    g=f[active.any(1)&(~active).any(1)]
    u=g[:,[0,1,2]]
    w=g[:,[1,2,0]]
    i=((h[u]<=z)&(h[w]>z)) | ((h[u]>z)&(h[w]<=z))
    a,b=v[u[i]],v[w[i]]
    q=a+(b-a)*((z-a[:,2])/(b[:,2]-a[:,2]))[:,None]
    return q.reshape(-1,2,3)[:,:,:2]

def extract():
    m=matrices((0,0,45)); h=neck.hair_angles(m[-1],np.eye(4),np.eye(4))
    v0,f,*_=lock('L');a=transform(m[-1],v0)
    b=bent('L',m[-1],h)[0]
    z=.911
    data=dict(rigid=section(a,f,z),bent=section(b,f,z))
    for k in ['body','shirt']:
        v=obstacle(k,m).v
        f=fixture(k)[1]
        data[k]=section(v,f,z)
    np.savez_compressed(HERE/'sections.npz',z=z,**data)
if __name__=='__main__':extract()
