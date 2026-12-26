"""Fit a rolled interior facing behind the original visible lapel edge.
No attempt is made to move the original garment or the strap."""
from carrier import *
import carrier
def hug(a,u,z):
    ll=.09;rr=.845
    y0=-baseline(-1,z)+1.5;y1=baseline(1,z)-1.5
    y=y0+(y1-y0)*clip01((u-ll)/(rr-ll))
    p=np.stack((xbase(y),y),axis=-1)
    for sig,t in [(-1,1-u/ll),(1,(u-rr)/(1-rr))]:
        m=t>0
        zz=z[m];h=1-t[m]
        orig=y_profile(a,sig,zz)
        ymax=baseline(sig,zz)
        dy=1.5;end=ymax-dy
        ye=hemm(sig,zz)+1.38
        v0=.48;v1=.77
        d=2.945
        low=xbase(ye)+d
        H=orig[:,0]-low
        def xy(x,y):return np.stack((x,y),axis=1)
        # Inner lapel runs close to the strap and rolls under past the leather's end.
        bb=xy(orig[:,0]-.54*H,orig[:,1]+.45)
        cc=xy(low+.155*H,ye-.45)
        dd=xy(low,ye)
        first=catmull(orig,bb,cc,dd,clip01(h/v0)[:,None])
        sy=ye+(end-ye)*clip01((h-v0)/(v1-v0))
        middle=xy(xbase(sy)+d,sy)
        angle=clip01((h-v1)/(1-v1))*np.pi
        y=end+dy*np.sin(angle)
        last=xy(xbase(y)+d*(1+np.cos(angle))*.5,y)
        pos=np.where((h<v0)[:,None],first,np.where((h<v1)[:,None],middle,last))
        pos[:,1]*=sig
        p[m]=pos
    return p
def build_refine():
    carrier.across=hug
    a=solve_boundary(read_host())
    o=generate(a)
    # Dark facing continues beyond the end of the leather and around the turn.
    u=(o['uv'][:,:,0].mean(axis=1)-.02)/.96
    o['zone']=((u>.09*.98)&(u<1-.155*.98)).astype('u1')
    stats(o)
    # Recompute in memory. Never overwrite the selected mesh or its predecessors.
    import io
    data=io.BytesIO()
    np.savez_compressed(data,**o)
    digest=hashlib.sha256(data.getvalue()).hexdigest()
    print('rebuilt hash',digest)
    stored=np.load(D/'patch.npz')
    for k,v in o.items():
        assert np.array_equal(stored[k],v),k
    print('All patch arrays match.')
    return o
if __name__=='__main__':build_refine()
