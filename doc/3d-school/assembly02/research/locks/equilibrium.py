"""Refine the guide against exact triangle distances, including multiple support patches."""
from solve import *
def prepare(side):
    b=room(side)
    # Partition only for contact discovery. Every vertex and face is still evaluated.
    g={}
    for i,(_,v,f) in b.items():
        if i not in [1,11]:continue
        z=v[f,2].mean(1)
        groups=np.floor(z/(4. if i==11 else 6.)).astype(int)
        for ix in np.unique(groups):
            region=f[ix==groups]
            g[(i,int(ix))]=Mesh(*compact(v,region))
    return g

def support(B,q,garm,gap=.30):
    X=B.surface(q)
    a=Mesh(X,B.f)
    act=[]
    for key,other in garm.items():
        r=a.check(other)
        d=r['distance_BU']
        if d>.92:continue
        if d<1.e-7:raise ValueError(('intersect',key,r))
        p,y=np.array(r['point_a']),np.array(r['point_b'])
        n=(p-y)/d
        iid=B.f[r['face_ids'][0]]
        tri=X[iid]
        uv=np.linalg.lstsq((tri[:2]-tri[2]).T,p-tri[2],rcond=None)[0]
        uvw=np.r_[uv,1-uv.sum()]
        act.append((key,d,p,n,iid,uvw))
    if not act:raise ValueError('No supporting clothing surfaces')
    vids=np.vstack([x[-2] for x in act]).ravel()
    weights=np.vstack([x[-1] for x in act])
    n=np.array([x[3] for x in act])
    def fn(q):
        c,R=B.F(q)
        i=B.ii[vids];t=B.a[vids]
        x=(1-t)*(c[i]+matvec(R[i],B.rel[vids]))+t*(c[i+1]+matvec(R[i+1],B.rel[vids]))
        return np.einsum('jk,jki,ji->j',weights,x.reshape(-1,3,3),n)
    J=np.column_stack([(fn(q+e)-fn(q-e))/2e-6 for e in np.eye(2*K)*1e-6])
    h=np.array([gap-x[1] for x in act])
    return J,h,act

def search(B,q,iterations=24,gap=.30):
    side=B.side
    garm=prepare(side)
    history=[]
    previous=[]
    for k in range(iterations):
        G,h,s=support(B,q,garm,gap)
        val,g,H=B.energy(q)
        dx,alpha=constrained(H,g,G,h)
        r=abs(dx).max()
        reaction=G.T@alpha
        relative=np.linalg.norm(g-reaction)/np.linalg.norm(g)
        constraints=[dict(piece=i,zone=z,distance_BU=float(d*.001),position_BU=(p*.001).tolist(),normal=n.tolist(),reaction_over_weight=float(mu))
                    for ((i,z),d,p,n,_,_),mu in zip(s,alpha) if d<gap+.001 or mu>1.e-7]
        rec=dict(step=k,energy_per_weight_BU=float(val*.001),residual_fraction=float(relative),max_q_step=float(r),
           support=constraints,clearance_shortfall_BU=float(h.max()*.001))
        history.append(rec)
        print(k,'energy %.7f relative %.6f step %.6f'%(val,relative,r),'  '.join(str(k)+': %.7f %.5f'%(d,al) for (k,d,_,_,_,_),al in zip(s,alpha) if al>0),flush=True)
        if relative<1.e-5 and r<1.e-6 and abs(h.max())<1.e-5:break
        if k==iterations-1:break
        # Mild underrelaxation when the active surface switches between neighboring triangles.
        f=.55 if k<6 else .30
        q=q+f*dx
    return q,history
def run2():
    v,f,ids,m,l=get();res=v.copy();out={}
    for side,letter in [(-1,'R'),(1,'L')]:
        pv,pf=compact(to_body(v)*1000,f[(l[f]==side).all(1)])
        B=Bundle(pv,pf,side)
        q0=np.array(json.loads((ROOT/'start.json').read_text())[letter]).ravel()
        q,hist=search(B,q0,iterations=22)
        rec=stats(B,q)
        rec['iterations']=hist
        out[letter]=rec
        X=B.surface(q)
        tri=f[(l[f]==side).all(1)]
        used=np.zeros(len(v),dtype=bool);used[tri]=True
        indices=np.flatnonzero(used)[B.free]
        res[indices]=to_d02(X[B.free]*.001).astype('f')
    d=patch(v,f,ids,m,l,res)
    path=ROOT/'patch2.npz'
    verify(path,d)
    print('hash',hashlib.sha256(path.read_bytes()).hexdigest())
    (ROOT/'equilibrium.json').write_text(json.dumps(out,indent=1)+'\n')
if __name__=='__main__':run2()

