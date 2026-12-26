"""E02: replace overlapping E01 wrist caps with indexed, UV-ready bridge strips.

Local construction coordinates are 0.001 BU. All exported coordinates are world
BU. Coordinates and face indices are relative to the untouched E02 work arrays.
"""
import hashlib
import json
import sys
from pathlib import Path
from collections import defaultdict
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
E1=ROOT.parent/'E01'
W=ROOT/'work'
OUT=ROOT/'research/wrist'
TAU=2*np.pi
CENTER=np.array([.04,-1.15])
R0=13.35
SHA=lambda arr:hashlib.sha256(np.ascontiguousarray(arr).tobytes()).hexdigest()


def dump(filename,data):
    def cast(a):
        if isinstance(a,np.ndarray):return a.tolist()
        if isinstance(a,np.generic):return a.item()
        raise TypeError(type(a))
    (OUT/filename).write_text(json.dumps(data,ensure_ascii=False,indent=2,default=cast,allow_nan=False)+'\n')


def frame(side):
    cfg=json.loads((E1/'research/wrist/remeasured.json').read_text())[side]
    axes=np.array(cfg['axes_columns'])
    axes[:,2]*=-1
    return np.asarray(cfg['plane_origin']),axes


def local(p,side):
    center,basis=frame(side)
    return (p-center)@basis*1000.


def world(q,side):
    center,basis=frame(side)
    return (q@basis.T*.001+center).astype('f4')


def polar(q):
    xy=q[:,:2]-CENTER
    return np.arctan2(xy[:,1],xy[:,0]),np.linalg.norm(xy,axis=1)


def cylinder(a,d,r):
    return np.column_stack((CENTER+r[:,None]*np.column_stack((np.cos(a),np.sin(a))),d))


def edges(f):
    return np.stack((f,np.roll(f,-1,axis=1)),axis=-1).reshape(-1,2)


def keys(e,n):
    return e[:,0].astype('i8')*n+e[:,1]


def unordered(e,n):
    return np.minimum(e[:,0],e[:,1]).astype('i8')*n+np.maximum(e[:,0],e[:,1])


def ordered_ring(q,ids,side):
    # Cut the U seam on the palm side. Positive U,V gives outward winding on
    # each side even though only L was originally reflected.
    a,r=polar(q[ids])
    sign=1 if side=='L' else -1
    u=np.mod(sign*(a-np.pi),TAU)/TAU
    order=np.argsort(u)
    return ids[order],u[order]


def path_at_height(q,f,h,halfwidth=.20,slope_max=.95,min_delta=.026):
    """Shortest forward loop on native edges, with exactly one azimuthal turn."""
    band=np.abs(q[:,2]-h)<halfwidth
    ids=np.flatnonzero(band)
    sub=f[band[f].all(1)]
    u,r=polar(q)
    e=edges(sub)
    # Both incident triangles need not be in this narrow band.
    e=np.unique(np.sort(e,axis=1),axis=0)
    a,b=e.T
    delta=(u[b]-u[a]+np.pi)%TAU-np.pi
    i,j=np.where(delta>=0,a,b),np.where(delta>=0,b,a)
    s=np.abs(delta)*.5*(r[i]+r[j])
    t=np.abs(q[j,2]-q[i,2])
    usable=(s>=min_delta)&(t<=s*slope_max)
    i,j,s,t=i[usable],j[usable],s[usable],t[usable]
    disp=(q[i,2]+q[j,2])*.5-h
    cost=np.hypot(s,t)*(1.+1.3*(disp/.064)**2+.93*(t/s)**2+.18*(.081/s-1)**2)
    adj=defaultdict(list)
    for a,b,c in zip(i.tolist(),j.tolist(),cost.tolist()):
        adj[a].append((b,c))
    near=ids[np.argsort(np.abs(q[ids,2]-h)+.03*np.abs(u[ids]))[:35]]
    for seed in near:
        phi=np.mod(u-u[seed],TAU)
        order=ids[np.argsort(phi[ids])].tolist()
        dist,prev={int(seed):0.},{}
        for a in order:
            if a not in dist: continue
            for b,w in adj[a]:
                if (b!=seed and phi[b]<=phi[a]) or (b==seed and phi[a]<6.): continue
                new=dist[a]+w
                vert=-1 if b==seed else b
                if new<dist.get(vert,1e6):
                    dist[vert]=new
                    prev[vert]=a
        if -1 not in prev:continue
        path=[];node=-1
        while node!=seed:
            node=prev[node]
            path.append(node)
        path=np.asarray(path[::-1])
        theta=u[path]
        dphi=(np.roll(theta,-1)-theta)%TAU
        assert abs(dphi.sum()-TAU)<1.e-8
        return path
    return None


def hand_ring(v,f,side='L'):
    center,basis=frame(side)
    d=(v@basis[:,2]-center@basis[:,2])*1000
    mask=(d>36.25)&(d<39.65)
    sub=f[mask[f].all(1)]
    ids,order=np.unique(sub,return_inverse=True)
    q=local(v[ids],side)
    fs=order.reshape(-1,3)
    tests=[]
    for level in [37.2,37.275,37.345,37.42,37.5,37.565,37.64,37.715,37.79,37.86,37.935,38.01,38.08]:
        ring=None
        for maxslope in [.7,.85,1.,1.25,1.5,2.]:
            ring=path_at_height(q,fs,level,slope_max=maxslope)
            if ring is not None:break
        if ring is None:continue
        z=q[ring,2]
        a,r=polar(q[ring])
        da=(np.roll(a,-1)-a)%TAU
        length=da*(r+np.roll(r,-1))*.5
        slope=np.abs(np.roll(z,-1)-z)/length
        score=2.0*slope.max()+np.quantile(slope,.95)+3.5*np.std(z-level)+2*np.ptp(z)+.2*np.std(length)/np.mean(length)+.03*abs(level-37.72)
        rec=dict(height=level,vertices=len(ring),score=score,projection_min=length.min(),projection_max=length.max(),
                 slope_max=slope.max(),slope_p95=np.quantile(slope,.95),d_min=z.min(),d_max=z.max(),d_mean=z.mean())
        print('ring',round(level,4),len(ring),'slope',np.round([rec['slope_max'],rec['slope_p95']],4),'range',np.round([rec['d_min'],rec['d_max']],4),'score',round(score,4),flush=True)
        tests.append((score,rec,ids[ring]))
    assert tests
    tests.sort(key=lambda item:item[0])
    dump('cuts.json',dict(frames='axial d in 1e-3 BU, increasing toward fingers',selected=tests[0][1],cuts=[q[1] for q in tests]))
    return tests[0][2]


def strip_labels(f,d,ring,level):
    """Cut the dual graph at the exact original edges and label the two sides."""
    n=len(d)
    near=np.abs(d-level)<.55
    idx=np.flatnonzero(near[f].any(1))
    fs=f[idx]
    a=edges(fs)
    kn=unordered(a,n)
    order=np.argsort(kn)
    same=np.flatnonzero(np.diff(kn[order])==0)
    ring_keys=unordered(np.stack((ring,np.roll(ring,-1)),axis=1),n)
    cut=np.isin(kn[order[same]],ring_keys)
    assert cut.sum()==len(ring)
    # Connected components after removing dual edges that cross the new seam.
    x,y=order[same[~cut]]//3,order[same[~cut]+1]//3
    component=np.arange(len(fs))
    while True:
        old=component.copy()
        a1,a2=component[x],component[y]
        np.minimum.at(component,np.maximum(a1,a2),np.minimum(a1,a2))
        component=component[component]
        if np.array_equal(old,component):break
    assert len(np.unique(component))==2
    centroid=d[fs].mean(1)
    keep=d[f[:,0]]>level
    keep[idx]=component==component[np.argmax(centroid)]
    assert not keep[idx[np.argmin(centroid)]]
    return keep


def body_cut(v,f):
    keep=np.ones(len(f),bool)
    rings={}
    for side in 'LR':
        q=local(v,side)
        inside=(np.linalg.norm(q[:,:2],axis=1)<24)&(q[:,2]>32.25)&(q[:,2]<48)
        rem=inside[f].any(1)
        boundary=np.unique(f[rem])
        boundary=boundary[~inside[boundary]]
        assert len(boundary)==96 and np.allclose(q[boundary,2],32.,atol=.0005)
        rings[side]=ordered_ring(q,boundary,side)[0]
        keep[rem]=False
    return keep,rings


def fourier(a,n):
    w=a[:,None]*np.arange(1,n+1)
    return np.column_stack((np.ones(len(a)),np.sin(w),np.cos(w)))


def radial_fit(body,hand,path):
    """Smooth axial derivative on each side of the join. Endpoints stay exact."""
    knots=[32.,31.4948,30.9583]
    end=hand[path,2].mean()
    p=[]
    for level in knots:
        rows=body[(np.abs(body[:,2]-level)<.0005)&(np.linalg.norm(body[:,:2],axis=1)<24)]
        assert len(rows)==96
        a,r=polar(rows)
        p.append(np.linalg.lstsq(fourier(a,18),r,rcond=None)[0])
    # One-sided second-order derivative on the arm surface.
    z=np.array(knots)-knots[0]
    slope=np.linalg.solve(np.column_stack((z*0+1,z,z*z)),p)[1]
    rows=hand[np.abs(hand[:,2]-end)<1.05]
    a,r=polar(rows)
    b=fourier(a,16)
    c=np.linalg.lstsq(np.column_stack((b,b*(rows[:,2:3]-end))),r,rcond=None)[0]
    c0,c1=np.split(c,2)
    def fit(a,d):
        u=fourier(a,18)
        v=fourier(a,16)
        t=(d-32.)/(end-32.)
        return ((1-3*t*t+2*t**3)*(u@p[0])+(3*t*t-2*t**3)*(v@c0)
                +(end-32.)*(t*(1-t)**2*(u@slope)+t*t*(t-1)*(v@c1)))
    return fit


def cost(a,b,c,qa,qb,qc):
    """Squared inverse mean ratio, constrained to the outward chart."""
    x,y,z=b-a,c-b,a-c
    area=np.linalg.norm(np.cross(x,y),axis=1)
    denom=np.sum(x*x+y*y+z*z,axis=1)
    quality=2*np.sqrt(3)*area/denom
    det=(qb[:,0]-qa[:,0])*(qc[:,1]-qa[:,1])-(qb[:,1]-qa[:,1])*(qc[:,0]-qa[:,0])
    return np.where((det>1.e-7)&(quality>.020),1./np.maximum(quality,1.e-6)**2,1.e13)


def zip_rings(left,right):
    """Find a nonfolding cyclic strip by dynamic programming over edge pairs."""
    n,m=len(left['id']),len(right['id'])
    a=np.vstack([left['q'],left['q'][0]])
    b=np.vstack([right['q'],right['q'][0]])
    x=np.column_stack((np.r_[left['u'],left['u'][0]+1.]*TAU*R0,a[:,2]))
    y=np.column_stack((np.r_[right['u'],right['u'][0]+1.]*TAU*R0,b[:,2]))
    center=np.searchsorted(y[:,0],x[:,0])
    radius=max(8,int(np.ceil(m/n))*5)
    i,j=np.broadcast_arrays(np.arange(n+1)[:,None],center[:,None]+np.arange(-radius,radius+1))
    keep=(j>=0)&(j<=m)
    i,j=i[keep],j[keep]
    up=np.minimum(i+1,n)
    rt=np.minimum(j+1,m)
    ca=cost(a[i],a[up],b[j],x[i],x[up],y[j])
    cb=cost(a[i],b[rt],b[j],x[i],y[rt],y[j])
    ca[i==n]=1.e14;cb[j==m]=1.e14
    def key(i,j):return i*(m+1)+j
    best={0:0.}
    back={}
    for p,q,wa,wb in zip(i.tolist(),j.tolist(),ca.tolist(),cb.tolist()):
        k=key(p,q)
        if k not in best:continue
        for step,weight in ((m+1,wa),(1,wb)):
            if weight>1.e11:continue
            nextval=best[k]+weight
            if best.get(k+step,1.e11)>nextval:
                best[k+step]=nextval
                back[k+step]=step
    p,q=n,m
    assert key(p,q) in best,(n,m)
    compact=[]
    while p>0 or q>0:
        if back[key(p,q)]==m+1:
            compact.append((p-1,p,n+1+q));p-=1
        else:
            compact.append((p,n+1+q,n+q));q-=1
    compact=np.array(compact[::-1],dtype='i4')
    global_ids=np.r_[left['id'],left['id'][0],right['id'],right['id'][0]]
    ua=left['u']-left['u'][0]
    ub=right['u']-right['u'][0]
    uv=np.column_stack((np.r_[ua,1.,ub,1.],np.repeat([left['v'],right['v']],[n+1,m+1])))
    return global_ids[compact],uv[compact]


def bridge(v,hv,side,bids,hids,style='fine'):
    body=local(v,side)
    hand=local(hv,side)
    b_ids,b_u=ordered_ring(body,bids,side)
    h_ids,h_u=ordered_ring(hand,hids,side)
    fit=radial_fit(body,hand,h_ids)
    ha,hr=polar(hand[h_ids])
    end=hand[h_ids,2].mean()
    hz=hand[h_ids,2]
    dev=hr-fit(ha,hz)
    sign=1 if side=='L' else -1
    V=[]
    K=[dict(q=body[b_ids],id=b_ids,u=b_u,v=0.)]
    base=len(v)+len(hv)
    def add(q):
        nonlocal base
        wp=world(q,side)
        points=local(wp,side)
        ids,u=ordered_ring(points,np.arange(len(q)),side)
        V.append(wp[ids])
        K.append(dict(q=points[ids],u=u,id=np.arange(base,base+len(q)),v=(points[:,2].mean()-32.)/(end-32.)))
        base+=len(q)
    nrows=21 if style=='fine' else 14
    widths=np.geomspace(.60,.103,nrows)
    stations=32.+np.cumsum(widths)/widths.sum()*(end-32.-.195)
    for i,z in enumerate(stations):
        n=int(np.clip(8*round((.86*TAU*R0/widths[i])/8),112,896))
        u=(np.arange(n)+(.25 if i%2 else .69))/n
        a=np.pi+sign*TAU*u
        # Approach the native irregular loop without moving a single original
        # point. Angular filtering keeps shallow local waviness from propagating
        # into the rest of the forearm.
        t=np.clip((z-(end-.75))/.55,0.,1.)
        dz=.65*t*np.mean([np.interp(u+j/n,h_u,hz-end,period=1.) for j in [-.5,0,.5]],axis=0)
        if i==nrows-1:
            dz=np.minimum(dz,np.interp(u,h_u,hz-end,period=1.)+.050)
        d=z+dz
        r=fit(a,d)+.18*t*np.interp(u,h_u,dev,period=1.)
        add(cylinder(a,d,r))
    q=cylinder(ha,hz-.087,fit(ha,hz-.087)+.50*dev)
    add(q)
    K.append(dict(q=hand[h_ids],id=len(v)+h_ids,u=h_u,v=1.))
    ff,uv=zip(*(zip_rings(a,b) for a,b in zip(K,K[1:])))
    return dict(
        bridge_v=np.vstack(V).astype('f4'),bridge_f=np.vstack(ff).astype('i4'),
        bridge_uv=np.vstack(uv).astype('f4'),
        ring_indices=np.concatenate([r['id'] for r in K]).astype('i4'),
        ring_offsets=np.r_[0,np.cumsum([len(r['id']) for r in K])].astype('i4'),
        ring_u=np.concatenate([r['u']-r['u'][0] for r in K]).astype('f4'),
        ring_v=np.concatenate([np.full(len(r['u']),r['v']) for r in K]).astype('f4'),
        ring_phase=np.array([r['u'][0] for r in K]),
        ring_d_BU=np.concatenate([r['q'][:,2] for r in K])*.001,
        body_count=np.int32(len(v)),hand_count=np.int32(len(hv))
    )


def mesh_quality(data,v,hv,side):
    bv,bf=data['bridge_v'],data['bridge_f']
    P=np.vstack([v,hv,bv])
    tri=P[bf].astype(float)
    edges=np.roll(tri,-1,axis=1)-tri
    ln=np.linalg.norm(edges,axis=2)
    n=np.cross(edges[:,0],edges[:,1])
    areas=np.linalg.norm(n,axis=1)*.5
    cosine=np.sum(-edges*np.roll(edges,1,axis=1),axis=2)/(ln*np.roll(ln,1,axis=1))
    angle=np.degrees(np.arccos(np.clip(cosine,-1,1)))
    centers=tri.mean(1)
    q=local(centers,side)
    xy=q[:,:2]-CENTER
    axis_normal=n@frame(side)[1][:,:2]
    normal_proj=np.sum(axis_normal*xy,axis=1)/(2*areas*np.linalg.norm(xy,axis=1))
    uv=data['bridge_uv']
    x,y=uv[:,1]-uv[:,0],uv[:,2]-uv[:,0]
    uv_area=(x[:,0]*y[:,1]-x[:,1]*y[:,0])*.5
    aspect=ln.max(1)/ln.min(1)
    assert np.isfinite(angle).all() and (areas>0).all()
    assert (normal_proj>0).all(),np.percentile(normal_proj,[0,1,5,50])
    assert (uv_area>0).all() and abs(float(uv_area.sum())-1)<.00001
    return dict(bridge_vertices=len(bv),bridge_triangles=len(bf),
                cross_sections=np.diff(data['ring_offsets']),min_angle_deg=angle.min(),
                min_angle_p01_p50=np.percentile(angle.min(1),[1,50]),max_ratio=aspect.max(),
                min_face_area_BU2=areas.min(),min_radial_cosine=normal_proj.min(),
                min_uv_area=uv_area.min(),total_uv_area=uv_area.sum())


def prepare():
    b=np.load(W/'cage.npz')
    v,f=b['v'],b['f']
    fixed=np.load(E1/'work/support_K.npz')
    assert np.array_equal(v,fixed['body_v']) and np.array_equal(f,fixed['body_f'])
    keep,rings=body_cut(v,f)
    p,counts=np.unique(b['parent'][keep],return_counts=True)
    assert (counts==32).all()
    if (OUT/'path.npy').exists():hids=np.load(OUT/'path.npy')
    else:
        h=np.load(W/'Hand.L.npz')
        hids=hand_ring(h['v'],h['f'])
        np.save(OUT/'path.npy',hids)
    for side in 'LR':
        h=np.load(W/f'Hand.{side}.npz')
        hv,hf=h['v'],h['f']
        origin,axes=frame(side)
        d=(hv@axes[:,2]-origin@axes[:,2])*1000.
        kh=strip_labels(hf,d,hids,d[hids].mean())
        data=bridge(v,hv,side,rings[side],hids)
        data.update(body_keep=np.flatnonzero(keep).astype('i4'),hand_keep=np.flatnonzero(kh).astype('i4'),
                    body_control_keep=p.astype('i4'))
        quality=mesh_quality(data,v,hv,side)
        print(side,quality,flush=True)
        dump(f'quality_{side}.json',quality)
        np.savez_compressed(OUT/f'join_{side}.npz',**data)


if __name__=='__main__':
    prepare()
