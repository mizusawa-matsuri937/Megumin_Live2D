from common import *
def ratios(v,t,q):
    out=np.empty(len(t))
    for j in range(0,len(t),90000):
        f=t[j:j+90000].T;end=j+len(f[0])
        a,b,c=v[f].astype(float)
        x,y,z=q[f].astype(float)
        e=b-a;h=c-a
        base=np.linalg.norm(e,axis=1)
        pos=(e*h).sum(1)/base
        A=np.linalg.norm(np.cross(e,h),axis=1)
        i=(y-x)/base[:,None];k=((z-x)-i*pos[:,None])*(base/A)[:,None]
        sq=(i*i+k*k).sum(1)
        det=cross(i,k)
        out[j:end]=(.5*sq+np.sqrt(np.maximum(0.,(.5*sq)**2-det**2)))/det
    return out
def load():
    V,f,u,cut=raw()
    v,t,q,c,e,counts=charts(cc(),V,f,u)
    def unwrap(name):
        x=np.load(here/name);a=np.empty_like(q);a[t]=x.astype(float)*4096
        assert np.array_equal(a[t],x.astype(float)*4096)
        return a
    a=unwrap('atlas_R.npy');b=unwrap('atlas_v2_R.npy')
    x=ratios(v,t,a);y=ratios(v,t,b)
    return v,t,c,e,a,b,x,y
if __name__=='__main__':
    v,t,c,e,a,b,x,y=load()
    for h in x,y:
        for k in np.argsort(h)[-5:]:
            print('face',k,c[k],x[k],y[k],a[t[k]].round(3).tolist(),b[t[k]].round(3).tolist())
        print('counts',np.histogram(h,[1,1.25,1.6,2,4,10,100])[0])
