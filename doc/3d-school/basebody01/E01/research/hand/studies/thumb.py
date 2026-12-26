from fit import *
def check():
    Q=m._move(X,m._path(1.),1.)
    thumb=(X[:,1]>.095)&(X[:,2]<.350)
    r=dist(Q)-m.RADIUS
    for a,b in zip([.26,.28,.30,.32,.34,.36],[.28,.30,.32,.34,.36,.38]):
        ii=np.flatnonzero((X[:,1]>.095)&(X[:,2]>=a)&(X[:,2]<b))
        j=ii[np.argmin(r[ii])]
        print('z %.2f'%a,'rod gap',round(r[j]*m.W,7),X[j].round(4),Q[j].round(4))
    a=Q[thumb]
    for x0,x1 in [(-.043,.015),(.015,.09)]:
        b=Q[(X[:,1]>=x0)&(X[:,1]<x1)&(X[:,2]<.100)]
        a0=a[::40]
        v=np.linalg.norm(a0[:,None,:]-b[::10][None,:,:],axis=2)
        i,j=np.unravel_index(np.argmin(v),v.shape)
        aa=a[np.linalg.norm(a-a0[i],axis=1)<.009]
        bb=b[np.linalg.norm(b-b[::10][j],axis=1)<.009]
        v=np.linalg.norm(aa[:,None,:]-bb[None,:,:],axis=2)
        i,j=np.unravel_index(np.argmin(v),v.shape)
        print('digit',x0,x1,len(aa),len(bb),'thumb gap',round(v.min()*m.W,7),aa[i].round(4),bb[j].round(4))
if __name__=='__main__':
    setter(np.load(here/'optimized.npy'))
    check()
