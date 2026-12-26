"""Actual fixed-world-Z, N01 camera-axis contour cuts within the moving nape window."""
from qualification import *

@lru_cache(None)
def planes():
    u,v=nf[:,[[0,1],[1,2],[2,0]]].reshape(-1,2).T
    return u,v

def silhouette(V):
    z,d,views,starts,e,s=ring_data()
    p=(1.-s)*V[e[:,0]]+s*V[e[:,1]]
    old=(1.-s)*nv[e[:,0]]+s*nv[e[:,1]]
    # Match the original silhouette's two end rings after motion to track the same band.
    ref=old@d.T
    height=[]
    for k in (.929,.943):
        i=np.argmin(abs(z-k))
        at=starts[i]+ref[starts[i]:starts[i+1]].argmax(0)
        height.append(p[at,2])
    lo,hi=np.array(height)
    u,w=planes()
    upward=(V[u,2]<V[w,2])&(V[u,2]<hi.max()+.0015)&(V[w,2]>lo.min()-.0015)
    a,b=V[u[upward]],V[w[upward]]
    active=(a[:,2]<b[:,2])
    a,b=a[active],b[active]
    spacing=.000125
    h0=(np.ceil(lo.min()/spacing)-9)*spacing
    h1=(np.floor(hi.max()/spacing)+9)*spacing
    lst=np.arange(h0,h1+.1*spacing,spacing)
    # Rasterize exact edge-plane intersections at all required slice heights.
    first=np.clip(np.searchsorted(lst,a[:,2],side='right'),0,len(lst))
    stop=np.clip(np.searchsorted(lst,b[:,2],side='right'),0,len(lst))
    counts=stop-first
    row=np.repeat(np.arange(len(a)),counts)
    ll=np.cumsum(counts)-counts
    ind=np.arange(len(row))+first[row]-ll[row]
    ratio=((lst[ind]-a[row,2])/(b[row,2]-a[row,2]))[:,None]
    x=a[row]+ratio*(b[row]-a[row])
    edge=x@d.T
    y=np.full((len(lst),len(views)),-np.inf)
    np.maximum.at(y,ind,edge)
    assert np.isfinite(y).all()
    theta=np.rad2deg(np.arctan((y[8:]-y[:-8])/.001))
    angle_abs=abs(theta[8:]-theta[:-8])
    out={}
    for j,k in enumerate(views):
        mask=(lst[8:-8]>=lo[j]-1.e-10)&(lst[8:-8]<=hi[j]+1.e-10)
        ix=np.where(mask)[0][np.argmax(angle_abs[mask,j])]
        out[k]=dict(peak_turn_deg=float(angle_abs[ix,j]),at_Z_BU=float(lst[ix+8]),low_Z_BU=lo[j],high_Z_BU=hi[j])
    return out

if __name__=='__main__':
    study=json.loads((HERE/'head-trials.json').read_text())
    out={}
    w=np.stack(list(neck.weights(nv).values()),1)
    for k,r in study['poses'].items():
        q=dual(nv,w,matrices(r['angles']))
        out[k]=silhouette(q)
    print('baseline',out['0_0_0'])
    for key in out['0_0_0']:
        print(key,sorted((v[key]['peak_turn_deg'],k) for k,v in out.items())[-5:])
    (HERE/'silhouette.json').write_text(json.dumps(out,indent=1,ensure_ascii=False,allow_nan=False)+'\n')
