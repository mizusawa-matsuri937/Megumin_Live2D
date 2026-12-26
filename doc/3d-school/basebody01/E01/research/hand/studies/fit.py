from search import *
params()
initial=np.r_[m.ANG.ravel(),m.CENTER[[0,2]],m.AXIS[[0,2]],m.PIV,m.TH,m.U[[0,2]],m.RADIUS,m.TIP]
scales=np.array([7.,7.,7.,7.,8.,8.,8.,8.,6.,6.,6.,6.,.006,.007,.05,.06,.005,.003,.009,4.,.04,.05,.003,5.])
def setter(v):
    raw=initial+v*scales
    m.ANG[:]=raw[:12].reshape(3,4)
    m.CENTER[[0,2]]=raw[12:14]
    m.AXIS[[0,2]]=raw[14:16]
    m.PIV[:]=raw[16:19]
    m.TH=raw[19]
    m.U[[0,2]]=raw[20:22]
    m.RADIUS=raw[22]
    m.TIP=raw[23]

X=P.astype(float)
y=X[:,1];z=X[:,2]
ix=np.searchsorted([-.11,-.049,.016,.091],y)
bin=2*ix+(z>np.array([.222,.17,.14,.16,.47])[ix]).astype(int)
bin[(z>.350)&(ix!=4)]=9
# 0 little distal 1 little proximal 2 3 ring 4 5 middle 6 7 index 8 thumb 9 palm
bin[(ix==4)&(z<.306)]=10
I=[np.flatnonzero(bin==j) for j in range(11)]

def score(v,p=X):
    setter(v)
    q=m._move(p,m._path(1.),1.)
    return 1000*(dist(q)-m.RADIUS)

def iterate(v,lam):
    gaps=score(v)
    ids=np.array([a[np.argmin(gaps[a])] for a in I])
    g=gaps[ids]
    target=np.array([.23,.23,.20,1.75,.20,.20,.20,.20,.20,2.0,.55])
    print('gaps  ',g.round(3),'err',np.linalg.norm(g-target).round(3),'bias',np.linalg.norm(v).round(3),flush=True)
    act=X[ids]
    h=.0001
    J=np.column_stack([(score(v+r,act)-g)/h for r in h*np.eye(len(v))])
    L=np.diag([1,1,1,.35,1,1,1,1,1,.23,1.])
    d=np.linalg.lstsq(np.vstack([L@J,lam*np.eye(len(v))]),np.r_[L@(target-g),-lam*v],rcond=None)[0]
    return v+d*min(.98,.76/max(abs(d)))
if __name__=='__main__':
    v=np.zeros(len(initial))
    for lam in [2.,1.,.7,.4,.2,.1,.08,.05,.05,.05]:
        v=iterate(v,lam)
    print(v.round(5));setter(v)
    print('params',(initial+scales*v).round(6))
    calc()
    np.save(here/'optimized.npy',v)
