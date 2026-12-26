"""C25 waist cut. All topology on an in-memory subset; original face ids survive."""
from waist import *
from cut import weld,edges
from scipy import sparse as sp
from scipy.sparse.csgraph import dijkstra
from scipy.ndimage import gaussian_filter1d
def norm(v):return v/np.maximum(np.linalg.norm(v,axis=-1,keepdims=True),1e-14)
def clip01(x):return np.clip(x,0,1)
def ease(x):
    s=clip01(x);return s*s*(3-2*s)
def xbase(y):
    return 80.5-.00235*y*y
def hemm(sign,z):
    if sign<0:return 43.5-.286*(z-682)
    return 39.7-.25*(z-682)
def belt(sign,z):
    return hemm(sign,z)+1.
def ztop(u):return 702.91-3.86*ease((np.abs(u)-np.where(u>0.,29.,30.7))/np.where(u>0.,5.55,5.9))
def zbottom(u):return 661.1+0.*u
def side_x(sign,z):
    if sign<0:return 83.05-.158*(z-682)+1.32*ease((z-685)/4.)*ease((699-z)/2.)
    return 87.65-.31*(z-682)
def read_host():
    h=np.load(tmp/'host.npz')
    p=h['verts'];f=h['faces'];zone=h['zone']
    assert p.shape==(2624450,3) and f.shape==(5173784,3)
    mark=(p[:,0]>.056)&(abs(p[:,1])<.070)&(p[:,2]>.647)&(p[:,2]<.715)
    ids=np.flatnonzero(mark[f].any(1))
    i=np.unique(f[ids])
    verts,a=weld(p[i])
    remap=np.empty(len(p),dtype='i4');remap[i]=a
    t=remap[f[ids]]
    nz=(t[:,0]!=t[:,1])&(t[:,1]!=t[:,2])&(t[:,0]!=t[:,2])
    a={'hostv':p,'hostf':f,'kept_zone':zone,'p':verts.astype('d')*1000.,'t':t[nz],'ids':ids[nz],'flat':ids[~nz],'flat_t':t[~nz]}
    return a
def solve_boundary(a):
    p,t=a['p'],a['t'];oid=a['ids']
    de,code,pair=edges(t);x,y,z=p.T
    i,j=de[pair[:,0]].T
    length=np.linalg.norm(p[i]-p[j],axis=1)
    cen=(p[i]+p[j])*.5
    u,v,w=cen.T
    # Oriented point normals along the inside of the black lapel return.
    aa,bb,cc=p[t].transpose(1,0,2)
    tn=np.cross(bb-aa,cc-aa)
    normal=norm(np.column_stack([np.bincount(t.ravel(),weights=np.repeat(tn[:,k],3),minlength=len(p))for k in range(3)]))
    a.update(normal=normal)
    # Locate the four seam corners on the unseen inward-facing side of each return.
    corner={}
    for sig in (-1,1):
        for bound in ('top','bottom'):
            h=699.03 if bound=='top' else 661.1
            target=side_x(sig,h)
            loss=((z-h)/.48)**2+((x-target)/.8)**2+((sig*y-hemm(sig,h)-1.5)/2.2)**2+20*np.maximum(normal[:,0]+.25,0)
            c=np.argmin(loss)
            print('corner',sig,bound,p[c].round(4),normal[c].round(3),flush=True)
            corner[sig,bound]=c
    def walk(ia,ib,cost,allowed=None,forward=None):
        if allowed is not None:
            allowed[[ia,ib]]=True
            cost=np.where(allowed[i]&allowed[j],cost,np.inf)
        good=np.isfinite(cost)
        if forward is None:
            graph=sp.csr_matrix((length[good]*cost[good],(i[good],j[good])),shape=(len(p),len(p)))
        else:
            left=good&forward[0];right=good&forward[1]
            graph=sp.csr_matrix((np.r_[length[left]*cost[left],length[right]*cost[right]],(np.r_[i[left],j[right]],np.r_[j[left],i[right]])),shape=(len(p),len(p)))
        dist,prev=dijkstra(graph,directed=forward is not None,indices=ia,return_predecessors=True)
        assert np.isfinite(dist[ib]),(ia,ib)
        path=[ib]
        while path[-1]!=ia:path.append(prev[path[-1]])
        return np.array(path[::-1],int)
    sides=[]
    for sig in (-1,1):
        d=(u-side_x(sig,w))**2/.48**2
        cost=1+d+.4*(sig*v-hemm(sig,w)-1.5)**2+.1*((p[i,2]-p[j,2])/length)**2+12*np.maximum((normal[i,0]+normal[j,0])*.5,0)
        allowed=(z>660)&(z<700)&(abs(x-side_x(sig,z))<2.5)&(abs(sig*y-hemm(sig,z))<6.)
        dz=z[j]-z[i]
        cost+=.25*(np.hypot(x[j]-x[i],y[j]-y[i])/np.maximum(abs(dz),.15))**2
        path=walk(corner[sig,'bottom'],corner[sig,'top'],cost,allowed,(dz>.08,dz<-.08))
        sides.append(path)
        print('side',sig,len(path),'deltaX',np.round(np.quantile(x[path]-side_x(sig,z[path]),[0,.5,1]),3),'deltaY',np.round(np.quantile(sig*y[path]-hemm(sig,z[path]),[0,.5,1]),3),'dzmin',round(np.min(np.diff(z[path])),3))
    tran=[]
    for bound,fn in [('top',ztop),('bottom',zbottom)]:
        dev=z-fn(y)
        cost=1+(.5*(dev[i]**2+dev[j]**2))/.42**2+.35*((dev[i]-dev[j])/length)**2
        allowed=(abs(dev)<np.where((y>28)&(z>697),2.9,1.5))&(abs(y)<60)&(x>65)&(z>=659.8)
        allowed[np.concatenate(sides)]=False
        if bound=='top':
            available=np.zeros(len(p),bool);available[t[a['kept_zone'][oid]==0].ravel()]=True
            allowed &= available
        slope=abs((dev[i]-dev[j])/np.maximum(abs(y[i]-y[j]),.12))
        central=(abs(v)<(np.where(v>0.,33.,35.65) if bound=='top' else 34.))
        cost+=1.45*slope**2*central
        dy=y[j]-y[i]
        path=walk(corner[-1,bound],corner[1,bound],cost,allowed,((dy>.06)|~central,(dy<-.06)|~central))
        tran.append(path)
        print(bound,len(path),'xyz span',np.round(p[path].min(0),3),np.round(p[path].max(0),3),'dev',np.round(np.quantile(dev[path],[0,.5,1]),3))
    # CCW in YZ, pointing out along +X.
    left,right=sides;up,low=tran
    ring=np.r_[low[:-1],right[:-1],up[::-1][:-1],left[::-1][:-1]]
    assert len(np.unique(ring))==len(ring)
    nxt=np.roll(ring,-1)
    bars=(np.minimum(ring,nxt).astype('i8')<<32)|np.maximum(ring,nxt)
    pairloc=np.searchsorted(code[pair[:,0]],bars)
    assert np.array_equal(code[pair[pairloc,0]],bars)
    barrier=np.zeros(len(pair),bool);barrier[pairloc]=True
    hit=pair[pairloc]
    choices=(de[hit[:,0],0]!=ring).astype(int)
    cut=hit[np.arange(len(ring)),choices];outside=hit[np.arange(len(ring)),1-choices]
    keepface=oid[outside%len(t)]
    original=a['hostf'][keepface,(outside//len(t)+1)%3]
    assert np.array_equal(a['hostv'][original].astype('d')*1000.,p[ring])
    adj=np.full(len(de),-1,dtype='i4')
    edge=pair[~barrier]
    adj[edge[:,0]]=edge[:,1]%len(t);adj[edge[:,1]]=edge[:,0]%len(t)
    adj=adj.reshape(3,-1).T
    removed=np.zeros(len(t),bool);front=np.unique(cut[:1]%len(t))
    while len(front):
        removed[front]=True
        ix=adj[front].ravel();front=np.unique(ix[(ix>=0)&(~removed[ix])])
    assert removed[cut%len(t)].all() and not removed[outside%len(t)].any()
    shared=np.intersect1d(np.unique(t[removed]),np.unique(t[~removed]))
    print('loop',len(ring),'shared',len(shared),'removed non-flat',removed.sum(),'bounds',p[np.unique(t[removed])].min(0),p[np.unique(t[removed])].max(0))
    assert np.array_equal(shared,np.sort(ring))
    flat=a['flat'][np.isin(a['flat_t'],t[removed]).all(1)]
    removed_global=np.sort(np.r_[oid[removed],flat]).astype('i4')
    assert np.all(a['kept_zone'][removed_global]==0)
    a.update(R=left,L=right,top=up,bottom=low,ring=ring,seam_original=original,removed=removed_global,retained=t[~removed])
    return a
def y_profile(a,sig,z):
    path=a['p'][a['R' if sig<0 else 'L']]
    x=np.interp(z,path[:,2],path[:,0]);y=np.interp(z,path[:,2],path[:,1])*sig
    return np.stack((x,y),axis=-1)

def baseline(sig,z):
    # Continue each inward-facing lapel into a concealed, rounded return.
    high=(7.55 if sig<0 else 9.45)
    return hemm(sig,z)+high

def catmull(p,q,r,s,h):
    return p+3*h*(q-p)+3*h*h*(p-2*q+r)+h*h*h*(-p+3*q-3*r+s)

def across(a,u,z):
    # From the inner return of the right coat facing to the inner return of the left.
    ll=.09;rr=.845
    y0=-baseline(-1,z)+1.5;y1=baseline(1,z)-1.5
    y=y0+(y1-y0)*clip01((u-ll)/(rr-ll))
    p=np.stack((xbase(y),y),axis=-1)
    for sig,t in [(-1,1-u/ll),(1,(u-rr)/(1-rr))]:
        m=t>0
        zz=z[m];h=1-t[m]
        orig=y_profile(a,sig,zz)
        ymax=baseline(sig,zz);end=ymax-1.5
        xe=xbase(end)
        H=orig[:,0]-xe
        def xy(x,y):return np.stack((x,y),axis=1)
        bb=xy(orig[:,0]-.21*H,orig[:,1]+.47*(ymax-orig[:,1]))
        cc=xy(xe+.67*H,ymax)
        dd=xy(xe+np.minimum(.30*H,3.8),ymax)
        ee=xy(xe+.08*H,ymax)
        ff=xy(xbase(end+.83),end+.83)
        gg=xy(xe,end)
        split=.728
        t0=catmull(orig,bb,cc,dd,clip01(h/split)[:,None])
        t1=catmull(dd,ee,ff,gg,clip01((h-split)/(1-split))[:,None])
        pos=np.where((h<=split)[:,None],t0,t1)
        pos[:,1]*=sig
        p[m]=pos
    return p

def boundary_path(path):
    s=np.r_[0.,np.cumsum(np.linalg.norm(np.diff(path,axis=0),axis=1))]
    j=np.argmin(path[:,1]);l=np.argmax(path[:,1])
    near=np.flatnonzero((np.arange(len(path))>j)&(np.arange(len(path))<l))
    ys=path[near,1]
    ix=np.array([near[abs(ys-y).argmin()] for y in (-34,-23,-11,0,11,23,34)])
    i=np.r_[0,j,ix,l,len(path)-1]
    assert np.diff(i).min()>0
    w=np.r_[0,.09*.728,.178,.257,.353,.45,.54,.63,.72,1-.155*.728,1.]
    return np.interp(s,s[i],w)
def interp(p,t,q):
    return np.column_stack([np.interp(q,t,v)for v in p.T])

def sew(a,b,sa,sb):
    # Two open chains of non-uniform edge sizes, shared UV endpoints.
    tri=[];i=j=0
    while i<len(a)-1 or j<len(b)-1:
        if j==len(b)-1 or (i<len(a)-1 and abs(sa[i+1]-sb[j])<=abs(sa[i]-sb[j+1])):
            tri.append((a[i],a[i+1],b[j]));i+=1
        else:
            tri.append((a[i],b[j+1],b[j]));j+=1
    return np.array(tri,'i4')
def generate(a,n=315,m=108):
    p=a['p'];ring=a['ring']; boundary=p[ring]
    reverse=np.full(len(p),-1,'i4');reverse[ring]=np.arange(len(ring))
    B=reverse[a['bottom']];T=reverse[a['top']];R=reverse[a['R']];L=reverse[a['L']]
    us=boundary_path(boundary[B]);ut=boundary_path(boundary[T])
    def sided(ids):
        z=boundary[ids,2]
        assert np.diff(z).min()>0
        cumulative=np.r_[0.,np.cumsum(np.linalg.norm(np.diff(boundary[ids],axis=0),axis=1))]
        return .20*cumulative/cumulative[-1]+.8*np.interp(z,[z.min(),668.5,696.3,z.max()],[0.,.17,.80,1.])
    tr=sided(R);tl=sided(L)
    param=np.empty((len(boundary),2))
    param[B]=np.c_[us,us*0];param[T]=np.c_[ut,ut*0+1]
    param[R]=np.c_[tr*0,tr];param[L]=np.c_[tl*0+1,tl]
    axis=np.arange(1,n)/n
    U,V=np.meshgrid(axis,np.arange(1,m)/m)
    u=U.ravel();v=V.ravel()
    b=interp(boundary[B],us,u);t=interp(boundary[T],ut,u)
    # The front buckle occupies the central opening. Curve it gently into the shirt.
    ext=ease((np.abs(2*u-.93)-.45)/.34)
    zlo=668.5;zhi=696.3
    bv=clip01(1-v/.17);tv=clip01((v-.80)/.20)
    z=zlo+(zhi-zlo)*clip01((v-.17)/.63)
    z+=(b[:,2]-zlo)*bv+(t[:,2]-zhi)*tv
    xy=across(a,u,z)
    # After matching the retained hem profile, blend toward the clean support.
    wb=ease(bv);wt=ease(tv)
    wb=(1.-ext)*ease((bv-.08)/.92)+ext*wb
    critical=ease((np.abs(t[:,1])-17)/5)*ease((33-np.abs(t[:,1]))/2.5)
    wt=(1.-ext)*ease((tv-.14)/.86)+ext*wt
    wt=wt*(1.-critical)+ease((tv-.39)/.61)*critical
    ed=ease(np.minimum(u/.073,(1-u)/.12))
    xy+=((b[:,:2]-across(a,u,b[:,2]))*wb[:,None]+(t[:,:2]-across(a,u,t[:,2]))*wt[:,None])*(1-ed[:,None])+((b[:,:2]-xy)*wb[:,None]+(t[:,:2]-xy)*wt[:,None])*ed[:,None]
    vx=np.vstack((boundary,np.c_[xy,z]))
    st=np.vstack((param,np.stack((u,v),1)))
    ids=np.arange(len(boundary),len(vx)).reshape(m-1,n-1)
    a1=ids[:-1,:-1].ravel();a2=a1+1;a3=a2+n-1;a4=a1+n-1
    tri=np.vstack((np.c_[a1,a2,a3],np.c_[a1,a3,a4],
                   sew(B,ids[0],us,axis),
                   sew(ids[-1],T,axis,ut),
                   sew(ids[:,0],R,V[:,0],tr),
                   sew(L,ids[:,-1],tl,V[:,0]))).astype('i4')
    uv=st[tri]
    h=uv[:,1]-uv[:,0];g=uv[:,2]-uv[:,0]
    signed=h[:,0]*g[:,1]-h[:,1]*g[:,0]
    if signed.min()<=0:
        print('negative UV',np.nonzero(signed<=0)[0][:10],uv[signed.argmin()])
    assert signed.min()>0
    uv=uv*[.96,.35]+[.02,.32]
    de,code,pairs=edges(tri)
    assert 3*len(tri)-2*len(pairs)==len(boundary)
    zone=((uv[:,:,0].mean(1)>.079)&(uv[:,:,0].mean(1)<.884)).astype('u1')
    do_smooth(vx,tri,len(boundary),7)
    refine(vx,tri,len(boundary),a["normal"][ring],uv)
    vx[:len(boundary)]=boundary
    out=dict(removed=a['removed'],verts=(vx*.001).astype('f4'),faces=tri,seam_local=np.arange(len(boundary),dtype='i4'),seam_original=a['seam_original'].astype('i4'),zone=zone,uv=uv.astype('f4'))
    assert np.array_equal(a['hostv'][out['seam_original']],out['verts'][out['seam_local']])
    return out
def stats(out):
    p=out['verts'].astype(float)*1000
    f=out['faces']
    de,co,pr=edges(f)
    aa,bb,cc=p[f].transpose(1,0,2)
    cross=np.cross(bb-aa,cc-aa);area=np.linalg.norm(cross,axis=1)/2;N=norm(cross)
    ang=np.rad2deg(np.arccos(np.clip((N[pr[:,0]%len(f)]*N[pr[:,1]%len(f)]).sum(axis=1),-1,1)))
    print('stats',len(p),len(f),'minArea',area.min(),'angle',np.quantile(ang,[.5,.95,.99,.999,1]),'angle>90',np.count_nonzero(ang>90))
    ids=pr[ang>90,0]%len(f)
    for j in ids[:7]:print('bad',j,p[f[j]].mean(0).round(3))
    print('back-facing central',((N[:,0]<0)&(abs(p[f,1].mean(1))<36)).sum())
    return ang
def do_smooth(v,t,start,steps):
    pair=np.vstack([t[:,[0,1]],t[:,[1,2]],t[:,[2,0]]])
    matrix=sp.csr_matrix((np.ones(len(pair)),pair.T),shape=(len(v),len(v)))
    matrix=sp.diags(1/np.maximum(matrix@np.ones(len(v)),1))@matrix
    for j in range(steps):
        v[start:]+=.41*((matrix@v)-v)[start:]

def refine(p,f,fixed,bn,uv):
    pair=np.vstack([f[:,[0,1]],f[:,[1,2]],f[:,[2,0]]])
    matrix=sp.csr_matrix((np.ones(len(pair)),pair.T),shape=(len(p),len(p)))
    matrix=sp.diags(1/np.maximum(matrix@np.ones(len(p)),1))@matrix
    ids=(np.min(f,axis=1)<fixed)
    for k in range(5):ids=np.isin(f,np.unique(f[ids])).any(1)
    t=f[ids]
    visible=(abs(p[t,1].mean(1))<35.5)
    for group in range(2):
        aa,bb,cc=p[f].transpose(1,0,2)
        normals=np.cross(bb-aa,cc-aa)
        vn=norm(np.column_stack([np.bincount(f.ravel(),weights=np.repeat(normals[:,k],3),minlength=len(p))for k in range(3)]))
        vn[:fixed]=bn
        for j in range(4):
            vn=norm(vn+.9*(matrix@vn))
            vn[:fixed]=norm(.55*vn[:fixed]+.45*bn)
        tgt=norm(vn[t].sum(axis=1))
        tgt[visible]=norm(.87*tgt[visible]+np.array([.13,0.,0.]))
        for _ in range(8):
            x,y,z=p[t].transpose(1,0,2)
            normal=np.cross(y-x,z-x)
            area=np.linalg.norm(normal,axis=1)
            signed=np.einsum('ij,ij->i',tgt,normal)
            edge2=np.minimum.reduce([np.sum((x-y)**2,axis=1),np.sum((y-z)**2,axis=1),np.sum((z-x)**2,axis=1)])
            residual=np.maximum.reduce((.68*area,np.minimum(.022,.095*np.sqrt(edge2)),np.full(len(t),.004)))-signed
            sel=residual>0
            if not np.any(sel):break
            tri=t[sel]
            grad=np.cross(p[tri[:,[1,2,0]]]-p[tri[:,[2,0,1]]],tgt[sel,None,:])
            grad[tri<fixed]=0.
            err=residual[sel]/np.maximum((grad*grad).sum((1,2)),1e-10)
            shift=grad*err[:,None,None]
            np.add.at(p,tri,.42*np.clip(shift,-.04,.04))
