"""E02 permanent neck join, pure numpy and the existing A02 intersection kernel.

Global triangle indices refer to the concatenated E01 K body, E01 refined
upper neck, and new bridge vertices, *before* dropping unused points.
No Blender project is opened. All input assets and E01 remain read-only.
"""
from __future__ import annotations
import hashlib
import json
from pathlib import Path
import sys
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
OLD=ROOT.parent/'E01'
OUT=ROOT/'research/neck'
CONTROL=ROOT/'work/cage.npz'
SOURCE=OLD/'work/support_K.npz'
SOCKET=OLD/'research/neck/socket_tangent.npz'
CENTER=np.array([.0421,0.])
LOW=.9345
HIGH=float(np.float32(.9384972))
TAU=2.*np.pi
ZBAND=np.array([.93505,.93567,.9362,.9367,.93716,.93757,.93793,.93823])
SIZES=[128,160,192,224,256,288,320,344]


def sha(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def length(p):
    return np.linalg.norm(p,axis=-1)


def unit(p):
    return p/length(p)[...,None]


def polar(t):
    return np.stack((np.cos(t),np.sin(t)),axis=-1)


def theta(p):
    return np.arctan2(p[...,1],p[...,0])


def cross2(x,y):
    return x[...,0]*y[...,1]-x[...,1]*y[...,0]


def collect(f):
    return np.concatenate([f[:,[0,1]],f[:,[1,2]],f[:,[2,0]]])


def boundaries(f):
    e=collect(f)
    _,ind,n=np.unique(np.sort(e,axis=1),axis=0,return_counts=True,return_index=True)
    assert n.max()<=2
    return e[ind[n==1]]


def ordered(ids,v):
    """The native upper loop has two tiny azimuth reversals. Follow halfedges."""
    nxt=dict(ids.tolist())
    assert len(nxt)==len(ids)
    k=ids[:,0]
    start=k[np.argmin(abs(abs(theta(v[k,:2]-CENTER))-np.pi))]
    out=[start]
    while nxt[out[-1]]!=start:
        out.append(nxt[out[-1]])
        assert len(out)<=len(ids)
    assert len(out)==len(ids)
    t=np.unwrap(theta(v[out,:2]-CENTER))
    if t[-1]<t[0]:
        out=[out[0]]+out[:0:-1]
    return np.array(out,dtype='i')


def ring_r(xy,t):
    """Ray/polygon section, measured in XY rather than nearest-vertex distance."""
    q=xy-CENTER
    a=theta(q)%TAU
    order=np.argsort(a)
    j=np.searchsorted(a[order],t%TAU)
    p=q[order[j-1]]
    r=q[order[j%len(q)]]
    return cross2(p,r)/cross2(polar(t),r-p)


def section(v,f,z):
    ix=v[f,2]>z
    cut=f[(ix.sum(1)>0)&(ix.sum(1)<3)]
    p,q=v[cut],v[np.roll(cut,-1,axis=1)]
    select=(p[:,:,2]>z)&(q[:,:,2]<=z)
    a,b=p[select],q[select]
    assert len(a)==len(cut)
    return a[:,:2]+(b-a)[:,:2]*((z-a[:,2])/(b[:,2]-a[:,2]))[:,None]


def qmetric(tri):
    a,b,c=np.moveaxis(tri,-2,0)
    n=np.cross(b-a,c-a)
    q=2*np.sqrt(3.)*length(n)/(((b-a)**2+(c-b)**2+(a-c)**2).sum(-1))
    return n,q


def zipper(v,lower,upper):
    """Least-cost, winding-aware strip triangulation on two closed edge paths."""
    n,m=len(lower),len(upper)
    a=np.r_[lower,lower[0]]
    b=np.r_[upper,upper[0]]
    def cost(p,q,r):
        norm=np.cross(q-p,r-p)
        nl=length(norm)
        score=2*np.sqrt(3.)*nl/(((q-p)**2+(r-q)**2+(p-r)**2).sum(-1))
        mid=((p+q+r)[...,:2]/3-CENTER)
        radial=(mid*norm[...,:2]).sum(-1)
        return np.where((radial>.28*length(mid)*nl)&(score>.01),score**-2,np.inf)
    takeA=cost(v[a[:-1],None],v[a[1:],None],v[None,b])
    takeB=cost(v[a,None],v[None,b[1:]],v[None,b[:-1]])
    dp=np.full((n+1,m+1),np.inf)
    path=np.zeros_like(dp,bool)
    dp[0,0]=0
    dp[1:,0]=np.cumsum(takeA[:,0])
    path[1:,0]=True
    dp[0,1:]=np.cumsum(takeB[0,:])
    for k in range(2,n+m+1):
        i=np.arange(max(1,k-m),min(k-1,n)+1)
        j=k-i
        x=dp[i-1,j]+takeA[i-1,j]
        y=dp[i,j-1]+takeB[i,j-1]
        dp[i,j]=np.minimum(x,y)
        path[i,j]=x<y
    assert np.isfinite(dp[n,m])
    out=[]
    i,j=n,m
    while i or j:
        if path[i,j]:
            out.append((a[i-1],a[i],b[j]))
            i-=1
        else:
            out.append((a[i],b[j],b[j-1]))
            j-=1
    return np.array(out[::-1],dtype='i')


def inputs():
    with np.load(SOURCE) as a,np.load(SOCKET) as b:
        v,f=a['body_v'].astype('d'),a['body_f']
        u,t=b['V'].astype('d'),b['F']
    if CONTROL.exists():
        with np.load(CONTROL) as c:
            assert np.array_equal(c['v'],v) and np.array_equal(c['f'],f)
    # Retain all evaluated lower rings through the approximately horizontal
    # 128-point section. Drop all cap polygons. Native source faces above the
    # clipped extension are complete. None of their vertices may be moved.
    bk=np.flatnonzero((v[f,2]<LOW+.00001).all(1)).astype('i')
    nk=np.flatnonzero((u[t,2]>HIGH).all(1)).astype('i')
    assert np.array_equal(np.unique(t[nk]),np.arange(21040))
    vb=ordered(boundaries(f[bk]),v)
    ub=ordered(boundaries(t[nk]),u)
    assert len(vb)==128 and len(ub)==344
    assert np.max(np.abs(v[vb,2]-LOW))<1.e-6
    return v,f,u,t,bk,nk,vb,ub


class Profile:
    def __init__(self,v,f,u,t,bk,nk,vb,ub):
        self.body=(v,f[v[f,2].max(1)>.932])
        self.neck=(u,t)
        self.t=T=np.arange(2048)*TAU/2048
        def sm(r):
            g=np.fft.rfft(r)
            g[25:]=0.
            return np.fft.irfft(g,n=len(r))
        def sample(source,z):
            return sm(ring_r(section(*source,z),T))
        self.low=sm(ring_r(v[vb,:2],T))
        self.dlow=(sample(self.body,LOW+.0005)-sample(self.body,LOW-.0005))/.001
        self.high=sm(ring_r(u[u[:,2]==HIGH,:2],T))
        self.dhigh=np.mean([(sample(self.neck,HIGH+h)-self.high)/h for h in (.00016,.00031,.00046)],axis=0)
        z=(LOW+HIGH)*.5
        self.correction=np.maximum(sample(self.body,z),sample(self.neck,z))-self.raw(z)
    def raw(self,z):
        d=HIGH-LOW
        a=(z-LOW)/d
        return ((1-a)**2*((1+2*a)*self.low+a*d*self.dlow)+a*a*((3-2*a)*self.high-(1-a)*d*self.dhigh))
    def ring(self,z,n,w):
        a=(z-LOW)/(HIGH-LOW)
        R=self.raw(z)+16.*(a*(1.-a))**2*self.correction*w
        # Equal arc spacing starting at the back of the neck.
        C=np.roll(CENTER+R[:,None]*polar(self.t),-len(R)//2,axis=0)
        ds=length(np.roll(C,-1,axis=0)-C)
        arcs=np.r_[0,np.cumsum(ds)]
        u=np.interp(np.arange(n)*arcs[-1]/n,arcs,np.linspace(-np.pi,np.pi,len(C)+1))
        rr=np.interp(u,self.t,R,period=TAU)
        return np.column_stack((CENTER+rr[:,None]*polar(u),np.full(n,z)))


def surface(inp,P,w):
    v,f,u,t,bk,nk,vb,ub=inp
    add=np.vstack([P.ring(z,n,w) for z,n in zip(ZBAND,SIZES)]).astype('f')
    xyz=np.vstack([v,u,add])
    start=len(v)+len(u)
    groups=[vb]
    for n in SIZES:
        groups.append(np.arange(start,start+n,dtype='i'))
        start+=n
    groups.append(ub+len(v))
    faces=np.vstack([zipper(xyz,i,j) for i,j in zip(groups[:-1],groups[1:])])
    assert len(faces)==2*len(add)+len(vb)+len(ub)
    return xyz,faces,groups,add


def quality(inp,xyz,faces,groups):
    v,f,u,t,bk,nk,vb,ub=inp
    n,q=qmetric(xyz[faces])
    combined=np.vstack([f[bk][(v[f[bk],2].max(1)>.9339)],faces,t[nk][u[t[nk],2].min(1)<.940]+len(v)])
    normals=unit(qmetric(xyz[combined])[0])
    e=collect(combined)
    N=len(xyz)
    a=e.min(1).astype('int64')*N+e.max(1)
    order=np.argsort(a)
    def get_angle(idx):
        p=idx.astype('int64')
        k=np.roll(p,-1)
        key=np.minimum(p,k)*N+np.maximum(p,k)
        j=np.searchsorted(a[order],key)
        assert (a[order[j]]==key).all() and (a[order[j+1]]==key).all()
        m=normals[order[j]%len(normals)]
        r=normals[order[j+1]%len(normals)]
        angles=np.degrees(np.arccos(np.clip((m*r).sum(1),-1.,1.)))
        return np.percentile(angles,[50,95,100]).tolist()
    zrings=np.linspace(LOW+.000001,HIGH,33)
    rad=np.arange(1024)*TAU/1024
    samples=[]
    ff=f[v[f,2].max(1)>.933]
    for z in zrings:
        rb=ring_r(section(v,ff,z),rad)
        rn=ring_r(section(u,t,z),rad)
        actual=ring_r(section(xyz,faces,z),rad)
        samples.extend(abs(actual-np.maximum(rb,rn)))
    return dict(qualities_min_P1_P5_median=np.percentile(q,[0,1,5,50]).tolist(),
                area_min_BU2=float(length(n).min()/2),error_BU_median_P95_max=np.percentile(samples,[50,95,100]).tolist(),
                rings_deg_median_P95_max=[get_angle(g) for g in groups])


def signed(uv):
    a,b,c=uv.transpose(1,0,2)
    return cross2(b-a,c-a)*.5


def geometry(lib,xyz,full):
    old,ff=np.unique(full,return_inverse=True)
    ff=ff.reshape(-1,3)
    compact=xyz[old]
    assert len(np.unique(compact,axis=0))==len(compact)
    e=collect(ff)
    code=e[:,0].astype('int64')*len(old)+e[:,1]
    reverse=e[:,1].astype('int64')*len(old)+e[:,0]
    assert len(np.unique(code))==len(code)
    assert np.array_equal(np.sort(code),np.sort(reverse))
    assert len(old)-len(code)//2+len(full)==2
    # Every undirected edge has exactly one halfedge in each direction.
    parent=np.arange(len(old),dtype='i')
    a,b=e.T
    while True:
        x,y=parent[a],parent[b]
        if np.array_equal(x,y):
            break
        np.minimum.at(parent,np.maximum(x,y),np.minimum(x,y))
        while not np.array_equal(parent,parent[parent]):
            parent=parent[parent]
    assert len(np.unique(parent))==1
    norms,Q=qmetric(xyz[full])
    area=length(norms)*.5
    volume=np.einsum('ij,ij->i',norms,xyz[full[:,0]]).sum()/6.
    assert area.min()>1.e-14 and volume>0
    mesh=lib.Mesh(compact,ff)
    check=mesh.check(mesh,ignore_shared=True,overlap_only=True)
    assert check['contacts']==0
    return dict(vertices=len(old),faces=len(full),connections=1,open_edges=0,exact_duplicates=0,
                winding_errors=0,euler=2,min_face_area_BU2=float(area.min()),
                volume_BU3=float(volume),nonadjacent=check)


def project(xyz,faces):
    pos=xyz[faces]
    cap=(pos[:,:,2]>.968).all(1)
    # Cylindrical posterior cut. Pick the branch per face so all corners on
    # an in-chart edge get identical UV values, including after float32 export.
    strip=pos[~cap]
    a=theta(strip[:,:,:2]-[.043,0.])
    t=a[:,:1]+(a-a[:,:1]+np.pi)%TAU-np.pi
    shift=np.rint((t-a)/TAU)-np.rint(t.mean(1,keepdims=True)/TAU)
    strip_uv=np.stack(((a+shift*TAU)*.0215,strip[:,:,2]),axis=2)
    # Top is star-shaped around this point. Map its unit direction by a
    # stereographic projection from the downward pole onto the tangent plane.
    p=pos[cap]-[.042,0,.959]
    cap_uv=p[:,:,:2]/(length(p)+p[:,:,2])[:,:,None]
    uv=np.empty((*faces.shape,2))
    # Match 3D and UV area per island before packing both with a single scale.
    areas=length(qmetric(pos)[0])*.5
    for mask,chart in ((~cap,strip_uv),(cap,cap_uv)):
        chart-=chart.min(axis=(0,1))
        chart*=np.sqrt(areas[mask].sum()/signed(chart).sum())
        uv[mask]=chart
    scale=.960/np.ptp(uv[~cap,:,0])
    uv*=scale
    uv[~cap]+=[.020,.020]
    uv[cap]+=[.020,uv[~cap,:,1].max()+.025]
    assert uv.max()<=.985 and uv.min()>=.015
    ret=uv.astype('f')
    assert signed(ret.astype('d')).min()>0
    return ret,cap,scale


def uv_overlaps(uv):
    """Positive-area SAT using conservative uniform-grid candidate pairs.

    Strictly positive separation is not required. Shared edges/vertices are
    allowed. All orientation tests on the actual rounded UVs use float64.
    """
    N=160
    lo=uv.min(1);hi=uv.max(1)
    a=np.floor(lo*N).astype('i')
    b=np.floor(hi*N).astype('i')
    count=(b[:,0]-a[:,0]+1)*(b[:,1]-a[:,1]+1)
    ids=np.repeat(np.arange(len(uv),dtype='i'),count)
    d=np.arange(len(ids))-np.repeat(np.cumsum(count)-count,count)
    x,y=np.divmod(d,b[ids,1]-a[ids,1]+1)
    keys=(a[ids,0]+x)*N+(a[ids,1]+y)
    order=keys.argsort()
    length=0
    clashes=[]
    src=ids[order]
    key=keys[order]
    def half(tri,opposite):
        # Positive orientation means the opposite triangle must cross the
        # open interior half-space of every edge for area overlap.
        for s in range(3):
            w=tri[:,s]
            z=tri[:,(s+1)%3]-w
            yield cross2(z[:,None,:],opposite-w[:,None,:]).max(1)>0.
    # Only emit each pair from the first common cell.
    for k in range(1,int(np.bincount(key).max())):
        hit=np.flatnonzero(key[k:]==key[:-k])
        i,j=src[hit],src[hit+k]
        first=np.maximum(a[i],a[j])
        valid=((first[:,0]*N+first[:,1])==key[hit])
        valid&=(np.minimum(hi[i],hi[j])>np.maximum(lo[i],lo[j])).all(1)
        i,j=i[valid],j[valid]
        length+=len(i)
        if not len(i):
            continue
        tri,opposite=uv[i],uv[j]
        ok=np.logical_and.reduce([*half(tri,opposite),*half(opposite,tri)])
        if ok.any():
            clashes.extend(np.column_stack([i[ok],j[ok]]).tolist())
    return dict(overlaps=len(clashes),pairs_tested=length,examples=clashes[:6])


def audit_uv(xyz,faces,uv,cap,scale):
    tri=xyz[faces]
    uv=uv.astype('d')
    areas=signed(uv)
    assert areas.min()>0
    report=uv_overlaps(uv)
    assert report['overlaps']==0,report
    report.update(faces=len(uv),bounds=[uv.min((0,1)).tolist(),uv.max((0,1)).tolist()],
        signed_area_min=float(areas.min()),flips=0,uv_units_per_BU=scale,area=float(areas.sum()))
    for key,k in [('strip',~cap),('cap',cap)]:
        points,j=np.unique(uv[k].reshape(-1,2),axis=0,return_inverse=True)
        j=j.reshape(-1,3)
        outer=boundaries(j)
        assert len(outer)==len(np.unique(outer))
        euler=len(points)-(len(j)+len(outer))//2
        loop=ordered(outer,np.c_[points,np.zeros(len(points))])
        assert len(loop)==len(outer) and euler==1
        A,B,C=tri[k].transpose(1,0,2)
        X,Y,Z=uv[k].transpose(1,0,2)
        a=length(B-A);b=((B-A)*(C-A)).sum(1)/a;c=np.sqrt(length(C-A)**2-b*b)
        r=(Y-X)/a[:,None]
        s=(Z-X-r*b[:,None])/c[:,None]
        det=cross2(r,s)
        tr=(r*r+s*s).sum(1)
        ratio=.5*(tr+np.sqrt(np.maximum(0.,tr*tr-4*det*det)))/det
        report[key]=dict(points=len(points),faces=len(j),boundary=len(outer),euler=euler,loops=1,
            stretch_ratio_median_P95_max=np.percentile(ratio,[50,95,100]).tolist(),
            scale_relative_P1_median_P99=np.percentile(np.sqrt(det)/scale,[1,50,99]).tolist())
    return report


def check():
    sys.dont_write_bytecode=True
    sys.path.insert(0,str(OLD/'src'))
    import hair_check
    lib=hair_check._geom()
    inp=inputs()
    P=Profile(*inp)
    v,f,u,t,bk,nk,vb,ub=inp
    candidates={}
    for w in (0.,.5,1.):
        xyz,bridge,groups,add=surface(inp,P,w)
        candidates[str(w)]=quality(inp,xyz,bridge,groups)
    w=.5
    xyz,bridge,groups,add=surface(inp,P,w)
    selected=t[nk]+len(v)
    patch=np.vstack([selected,bridge])
    full=np.vstack([f[bk],patch])
    audit=geometry(lib,xyz,full)
    print('geometry',audit,flush=True)
    uv,cap,scale=project(xyz,patch)
    test=audit_uv(xyz,patch,uv,cap,scale)
    print('UV',test,flush=True)
    # Vertices appearing in different charts or on both strip cut edges.
    pairs=np.column_stack([patch.ravel(),uv.reshape(-1,2)])
    unique=np.unique(pairs,axis=0)
    n=np.bincount(unique[:,0].astype('i'))
    seams=np.flatnonzero(n>1)
    output=dict(body_keep=bk,neck_keep=nk,bridge_v=add,bridge_f=bridge,
        neck_uv=uv[:len(nk)],bridge_uv=uv[len(nk):],lower_ring=vb,
        upper_ring=ub+len(v),bridge_ring_sizes=np.array(SIZES,'i'),
        seam_vertices=seams.astype('i'),neck_cap_uv=cap[:len(nk)])
    OUT.mkdir(parents=True,exist_ok=True)
    path=OUT/'join.npz'
    if path.exists():
        with np.load(path) as previous:
            assert set(previous.files)==set(output)
            for key,value in output.items():
                assert np.array_equal(previous[key],value),f'Changed {key}: use a fresh E02 work directory'
    else:
        with (OUT/'join.pending').open('xb') as fp:
            np.savez_compressed(fp,**output)
        (OUT/'join.pending').rename(path)
    # Measure the alternatives before and after removal of the temporary
    # clipping row. Distances and triangle quality refer to this local cut.
    def rim_info(which):
        faces=t[(u[t,2]>=which).all(1)]
        e=boundaries(faces)
        L=length(u[e[:,1]]-u[e[:,0]])
        _,q=qmetric(u[faces])
        return dict(boundary=len(e),minimum_edge_BU=float(L.min()),q_below_01=int((q<.1).sum()))
    cut_choice=dict(clipped=rim_info(HIGH),native=rim_info(np.nextafter(HIGH,np.inf)))
    summary=dict(input_sha256=dict(body=sha(SOURCE),neck=sha(SOCKET)),sha256=sha(path),
        preserved_neck_vertices=len(np.unique(t[nk])),base_vertex_count=len(v),upper_vertex_count=len(u),
        arrays={name:list(value.shape) for name,value in output.items()},selected=w,candidates=candidates,
        geometry=audit,uv=test,cut_choice=cut_choice)
    (OUT/'checks.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n')
    return output


if __name__=='__main__':
    check()
