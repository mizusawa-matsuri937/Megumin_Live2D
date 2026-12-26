"""Optional organic lateral forefoot contact. World BU delta only."""
from footwear import *


def step(x,a,b):
    t=np.clip((x-a)/(b-a),0.,1.)
    return t*t*(3-2*t)


def patch(v,s):
    sign=SIDES[s][0]
    x,y,z=(v.astype(float)*[1000,1000*sign,1000]-[0,66.7 if sign==1 else 67.4,18]).T
    w=step(x,59,65.)*step(x,71.35,65.)*step(y,1,11.8)*step(y,20.6,12.5)*step(z,8,1.6)
    sel=w>1.e-9
    h=np.min(z[sel]/w[sel])+.078
    t=z[sel]-h*w[sel]
    eps=.065
    t=np.where(t<eps,np.maximum(0.,t+eps)**2/(4*eps),t)
    out=v.copy()
    out[sel,2]=.018+t*.001
    delta=out-v
    return delta


def flat(v,f):
    x,z=v[:,0],v[:,2]
    a=f.ravel();b=np.roll(f,-1,axis=1).ravel()
    low=[]
    for X in np.arange(.054,.073,.00025):
        sel=(x[a]<X)&(x[b]>=X)
        i,j=a[sel],b[sel]
        low.append(np.min(z[i]+(z[j]-z[i])*(X-x[i])/(x[j]-x[i])))
    return np.array(low)


def normals(v,f):
    a,b,c=v[f].astype(float).transpose(1,0,2)
    N=np.cross(b-a,c-a)
    return N/np.linalg.norm(N,axis=1)[:,None]


def check(s,st,dv):
    d=data_for(s)
    v=np.load(W/f'{st}{s}.npz')['v']
    u=v+dv
    f=d['f']
    toe=np.unique(f[d['parent']>=648])
    assert not dv[toe].any()
    assert not dv[v[:,2]<.01801].any()
    assert u[:,2].min()==v[:,2].min()
    affected=np.any((dv[f,2]!=0),axis=1)
    g=f[affected]
    n=normals(u,g)
    ref=normals(v,g)
    base=normals(d['v'],f)
    dot=np.einsum('ij,ij->i',normals(u,f),base)
    assert np.all(dot>0)
    phase=abs(flat(v,f)-flat(u,f))/.00025
    use=(dv[:,2]!=0)&(u[:,2]<.018010001)
    return {'moved':int(np.count_nonzero(dv[:,2])),
            'max_displacement_BU':float(-dv[:,2].min()),
            'contact_samples':int(use.sum()),
            'new_contact_center_BU':u[use].mean(0).tolist(),
            'delta_inner_sole_profile_max_px':float(phase.max()),
            'delta_inner_sole_profile_mean_px':float(phase.mean()),
            'max_rot_deg':float(np.rad2deg(np.arccos((n*ref).sum(1).min()))),
            'min_dot_E02':float(dot.min())}


if __name__=='__main__':
    ds={s:patch(np.load(W/f'satin{s}.npz')['v'],s) for s in SIDES}
    report={k:{s:check(s,k,ds[s])for s in SIDES} for k in ('satin','finish')}
    print(report)
    np.savez_compressed(HERE/'lateral.npz',**ds)
    save('lateral.json',report)
