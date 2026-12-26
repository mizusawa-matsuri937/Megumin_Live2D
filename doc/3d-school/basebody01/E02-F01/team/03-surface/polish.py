"""Higher-order continuity pass. Keep the earlier strong and soft tests independent."""
from refine_surface import *
from scipy.ndimage import gaussian_filter1d


def shell(v):
    x,y,z = v.T
    shell = v.copy()
    # Preserve both radius and slope at the Achilles. A single smoothing scale
    # across the sharp posterior arc and wide instep would tighten this arc.
    rear = fade(x,11.,3.)*fade(z,18.,37.)*fade(z,75.,56.)
    shell[:, 1] += .055 * y * rear
    # Progressive heel roll with a low, nearly flat, supported centre.
    heel = fade(x,-5.,7.)*fade(x,31.,16.)
    shell[:,2] -= .842*heel*fade(abs(y+.22),1.,10.5)*bell(z,0.,5.65)*np.maximum(z,0.)
    shell[:,1] += (.05*y-.10)*heel*fade(z,15.,5.)*fade(abs(y),4.6,10.)
    shell[:,0] -= .42*bell(x,-2.8,3.8)*bell(z,1.6,3.3)*fade(x,5.,0.)
    # Move the leading heel rise along x rather than scaling very low z.
    rise = .50*bell(x,24.5,6.6)*fade(x,17.7,24.) - .205*bell(x,46.,6.8)
    shell[:,2] += rise*fade(z,14.,5.)*fade(x,61.,55.)
    # Transfer more fullness to the upper wall than to the plantar edge.
    scale = fade(abs(y), 5., 18.)*bell(x,58.,15.)*fade(x,75.,64.)
    out = (1.80+.21*np.tanh(y/6.))*bell(z,14.,6.2)
    inward = (.84-.29*np.tanh(y/5.))*bell(z,5.3,5.25)
    shell[:,1] += np.sign(y)*(out-inward)*scale
    return shell


def smooth_crest(v, f):
    # Re-evaluate the crest against the inner mask after tangent-space fitting.
    # Work on shape residuals to avoid flattening the target profile itself.
    x,y,z=v.T
    s,h=(x-z)*K,(x+z)*K
    u,t=np.arange(-36.,56.01,.25),np.arange(-14.,14.01,.25)
    b=dorsal_field(v,f)(u[:,None],t[None,:])
    for row in b:
        valid=np.isfinite(row)
        row[:]=np.interp(t,t[valid],row[valid])
    ht=top_profile(u)
    residual=b-ht[:,None]
    high=gaussian_filter(residual,(5.25*4,.8*4),mode='nearest')
    high -= high.max(axis=1,keepdims=True)
    offs=gaussian_filter(high-residual,(1.2*4,.85*4),mode='nearest')
    field=RectBivariateSpline(u,t,offs).ev(s,y)
    mask=fade(s,-28.,-14.)*fade(s,44.,28.)*fade(h,35.,45.)*fade(abs(y),14.,9.)
    mask*=fade(z,7.,15.)*fade(x,15.,28.)*fade(x,75.,65.)
    delta=K*.87*mask*field
    return v+np.c_[delta,0.*delta,delta]


def produce(v, raw, f, q):
    g=adjacency(v,q)
    x, y, z=v.T
    p=shell(instep(v, raw, f, 1.))
    body=fade(x,75.,62.)*fade(z,76.,48.)
    keep_achilles=1.-.95*fade(x,10.,2.)*fade(z,16.,30.)
    mask=body*keep_achilles
    bilat=fade(x,15.,28.)*fade(x,61.,50.)*fade(z,15.,26.)*fade(z,57.,42.)
    p=fair_surface(p,f,g,4.95, (.60+.38*bilat)*mask*fade(z,12.,23.))
    p=fair_surface(p,f,g,3.85, .92*mask*fade(z,3.,18.))
    p=smooth_crest(p,f)
    p=fair_surface(p,f,g,3.45, .76*mask*fade(z,4.,16.))
    # Keep the E02 insole contact set fixed through the surface passes.
    dist=cKDTree(v[z<.001]).query(v)[0]
    contact_free=fade(dist,0.,4.)*fade(z,.001,.65)
    p=fair_surface(p,f,g,2.05, .80*mask*contact_free)
    # A local bi-Laplacian pass fairing the low arc treats the changing
    # ring directions continuously and keeps the supported zone locked.
    low=body*fade(z,18.,9.)*fade(dist,0.,4.5)
    for _ in range(8):
        diff=p-g@p
        p-=(.23*low[:,None])*(diff-g@diff)
    p+=.29*low[:,None]*(g@p-p)
    p[z<.001]=v[z<.001]
    p[x>=75.]=v[x>=75.]
    return p


def maxima(v,g):
    f,q=g['f'],g['q']
    n=unit(np.cross(v[q[:,2]]-v[q[:,0]],v[q[:,3]]-v[q[:,1]]))
    edges=np.sort(np.c_[q.ravel(),np.roll(q,1,axis=1).ravel()],axis=1)
    idx=np.argsort(edges[:,0]*len(v)+edges[:,1])
    pairs=np.flatnonzero(np.all(edges[idx[:-1]]==edges[idx[1:]],axis=1))
    angle=np.degrees(np.arccos(np.clip((n[idx[pairs]//4]*n[idx[pairs+1]//4]).sum(axis=1),-1.,1.)))
    a,b,c=v[f].transpose(1,0,2)
    fn=unit(np.cross(b-a,c-a))
    diag=np.degrees(np.arccos(np.clip((fn[::2]*fn[1::2]).sum(axis=1),-1,1)))
    def localize(x,y,z,d):
        def peak(sel):
            j=np.flatnonzero(sel)[d[sel].argmax()]
            return np.array([d[j],x[j],y[j],z[j]]).round(3).tolist()
        return dict(achilles=peak((x<7)&(z>26)&(z<68)),
                    heel=peak((x<30.)&(z<25.)),
                    dorsal=peak((x>=26)&(x<57)&(z>23)&(z<53)),
                    arch=peak((x>=30)&(x<56)&(z<=23)))
    return dict(
        edge=localize(*v[edges[idx[pairs]]].mean(axis=1).T,angle),
        diagonal=localize(*v[q].mean(axis=1).T,diag))


def main():
    original = [local(g['v'],s) for g,s in zip(base,[1,-1])]
    vertices = [np.load(W/f'fit{k}.npz')['v'] for k in 'LR']
    left,right=[local(v,s) for v,s in zip(vertices,[1,-1])]
    _,mirror=cKDTree(original[0]).query(original[1])
    g=base[0]
    raw=np.load(W/'projection.npz')['k']
    u=produce(left,raw,g['f'],g['q'])
    d=u-left
    result=dict(max_offset_mBU=round(np.linalg.norm(d,axis=1).max(),4),
                profile=profile_report(u,g['f']))
    deltas={}
    for k,s,fit,before,g0,o,shift in zip('LR',[1,-1],vertices,[left,right],base,original,[d,d[mirror]]):
        world_v=world(before+shift,s)
        delta=world_v-fit
        assert not delta[before[:,2]>80.].any()
        assert not delta[before[:,0]>75.01].any()
        assert not delta[before[:,2]<.001].any()
        assert world_v[:,2].min()==fit[:,2].min()
        deltas[k]=delta
        result[k]=geometry_report(local(fit+delta,s),g0,o)
        result[k]['peaks']=maxima(local(fit+delta,s),g0)
        assert result[k]['flipped']==0
    print(json.dumps(result,ensure_ascii=False),flush=True)
    (HERE/'polish.json').write_text(json.dumps(result,indent=2)+'\n')
    np.savez_compressed(HERE/'polish.npz',**deltas)


if __name__=='__main__':
    main()
