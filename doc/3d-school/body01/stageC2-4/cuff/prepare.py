"""Local C01 sleeve surgery. Read original C01 by memory map, emit only patch plus keep indices."""
from pathlib import Path
import sys, json, hashlib, heapq, math
import numpy as np
sys.dont_write_bytecode=True
D=Path(__file__).resolve().parent
OLD=D.parents[1]/'stageC2'
sys.path.insert(0,str(OLD/'interfaces'))
from slices import load,Cutter,unit,INPUT
A=json.loads((OLD/'interfaces'/'anchors.json').read_text())
TAU=2*np.pi
def weld(p):
    order=np.lexsort(p.T)
    first=np.r_[True,(p[order[1:]]!=p[order[:-1]]).any(1)]
    w=np.empty(len(p),np.int32)
    w[order]=first.cumsum()-1
    return p[order[first]],w
def localize(points,faces,side):
    name='right' if side<0 else 'left'
    a=A[name];o=np.array(a['origin'])
    n=unit([-.122,-side*.375,.915])
    u=unit([1.,0.,0.]-n*n[0])
    mat=np.array([u,np.cross(n,u),n])
    assert np.max(abs(mat[-1]-a['axis_to_elbow']))<1e-7
    q=(points-o)@mat.T
    mask=(q[:,2]<.106)&(q[:,2]>-.141)&(np.hypot(q[:,0],q[:,1])<.082)&(points[:,1]*side>.1)
    chosen=np.flatnonzero(mask[faces[:,0]]|mask[faces[:,1]]|mask[faces[:,2]])
    f=faces[chosen]
    ids=np.unique(f)
    p,w=weld(points[ids])
    remap=np.empty(len(points),dtype=np.int32)
    remap[ids]=w
    t=remap[f]
    nonflat=(t[:,0]!=t[:,1])&(t[:,0]!=t[:,2])&(t[:,1]!=t[:,2])
    flat=chosen[~nonflat];flatverts=t[~nonflat]
    loc=(p-o)@mat.T
    return dict(name=name,side=side,mat=mat,o=o,p=p,q=loc,ids=chosen[nonflat],t=t[nonflat],flat=flat,flatverts=flatverts)

def edges(t):
    directed=np.concatenate((t[:,[0,1]],t[:,[1,2]],t[:,[2,0]]))
    # Keep oriented edge locations. Face index = location % number of triangles.
    lo=directed.min(axis=1).astype('int64');hi=directed.max(axis=1)
    code=(lo<<32)|hi
    order=code.argsort()
    eq=(code[order[1:]]==code[order[:-1]])
    assert not (eq[:-1]&eq[1:]).any()
    start=np.flatnonzero(eq)
    pair=np.stack((order[start],order[start+1]),axis=1)
    assert np.all(directed[pair[:,0]]==directed[pair[:,1],::-1])
    return directed,code,pair

def seam(q,directed,pair,target=.020):
    ind=pair[:,0]
    a,b=directed[ind].T
    dist=np.abs(q[:,2]-target)
    r=np.linalg.norm(q[:,:2],axis=1)
    inside=(dist<.002)&(r>.023)&(r<.053)
    ok=inside[a]&inside[b]
    a,b=a[ok],b[ok]
    theta=(np.arctan2(q[:,1],q[:,0])+TAU)%TAU
    d=(theta[b]-theta[a]+np.pi)%TAU-np.pi
    a,b=np.where(d>0,a,b),np.where(d>0,b,a)
    delta=abs(d)
    length=np.linalg.norm(q[a]-q[b],axis=1)
    arc=delta*(r[a]+r[b])*.5
    # Optimize path length, planarity and forward progress; discourage skinny wedges.
    cost=length*(1+.24*(dist[a]**2+dist[b]**2)/.00055**2+.25*(length/np.maximum(arc,2e-5)-1)**2+.06*(abs(q[a,2]-q[b,2])/.0004)**2)
    graph={}
    for i,j,c,angle,prog in zip(a,b,cost,delta,arc):
        if prog>7e-5 and angle<.13:graph.setdefault(i,[]).append((j,c))
    start_list=sorted([i for i in graph if abs(theta[i]-.02)<.03 and abs(r[i]-.038)<.009],key=lambda i:dist[i])
    best=None
    for start in start_list[:14]:
        h=[(0.,start)];last={};seen=set();levels={start:0.};cycle=[]
        while h:
            w,i=heapq.heappop(h)
            if i in seen:continue
            if best is not None and w>=best[0]:break
            seen.add(i)
            for j,c in graph.get(i,[]):
                if j==start:
                    path=[i]
                    while path[-1]!=start:path.append(last[path[-1]])
                    cycle.append((w+c,path[::-1]));continue
                if j in seen:continue
                if levels.get(j,np.inf)>w+c:
                    levels[j]=w+c;last[j]=i;heapq.heappush(h,(w+c,j))
        if cycle:
            tmp=min(cycle)
            if best is None or tmp[0]<best[0]:best=tmp
    assert best is not None
    loop=np.array(best[1],dtype='i4')
    b=np.roll(loop,-1)
    assert abs(np.sum((theta[b]-theta[loop])%TAU)-TAU)<1e-6
    assert r[loop].min()>.024 and r[loop].max()<.054
    print('seam',len(loop),'axial',q[loop,2].min(),q[loop,2].max(),'radii',r[loop].min(),r[loop].max(),'spacing',np.quantile(r[loop]*((theta[b]-theta[loop])%TAU),[0,.5,1]))
    return loop

def disconnect(a,faces):
    q,t,orig=a['q'],a['t'],a['ids']
    directed,code,pair=edges(t)
    loop=seam(q,directed,pair)
    nextv=np.roll(loop,-1)
    boundary=(np.minimum(loop,nextv).astype(np.int64)<<32)|np.maximum(loop,nextv)
    barrier=np.isin(code[pair[:,0]],boundary)
    assert int(barrier.sum())==len(loop)
    eidx=pair[barrier]
    eidx=eidx[code[eidx[:,0]].argsort()[boundary.argsort().argsort()]]
    choices=(directed[eidx[:,0],0]!=loop).astype(int)
    retained=eidx[np.arange(len(loop)),choices]
    discarded=eidx[np.arange(len(loop)),1-choices]
    assert np.all(directed[retained,0]==loop)
    assert np.all(directed[discarded,0]==nextv)
    # Orient new triangles to reverse the existing retained half-edges.
    seam_original=faces[orig[retained%len(t)],retained//len(t)]
    nei=np.full(len(directed),-1,dtype='i4')
    dual=pair[~barrier]
    nei[dual[:,0]]=dual[:,1]%len(t);nei[dual[:,1]]=dual[:,0]%len(t)
    nei=nei.reshape((3,-1)).T
    removed=np.zeros(len(t),bool);front=np.unique(discarded%len(t))
    while len(front):
        removed[front]=True
        near=nei[front].ravel()
        assert near.min()>=-1
        front=near[(near>=0)&(~removed[near])]
        front=np.unique(front)
    assert not np.any(removed[retained%len(t)])
    z=np.unique(t[removed])
    retainz=np.unique(t[~removed])
    assert np.array_equal(np.intersect1d(z,retainz),np.sort(loop))
    flat_removed=np.isin(a['flatverts'],z).all(1)
    result=np.r_[orig[removed],a['flat'][flat_removed]]
    print('removed',len(result),'flat',flat_removed.sum(),'bounds',q[z].min(0),q[z].max(0))
    assert q[z,2].min()<-.08 and q[z,2].max()<.052
    assert np.hypot(q[z,0],q[z,1]).max()<.057
    seam_neighbour=faces[orig[retained%len(t)],(retained//len(t)+1)%3]
    a.update(loop=loop,seam_original=seam_original,seam_neighbour=seam_neighbour,removed=result,retained=t[~removed])
    return a

def radial(ring,theta):
    z=ring['q']
    a=np.arctan2(z[:,1],z[:,0])
    r=np.linalg.norm(z,axis=1)
    return np.interp(theta,a,r,period=TAU)
def smooth(x,sigma):
    # Periodic Gaussian filter on a measured profile, in angular sample units.
    k=np.fft.rfftfreq(len(x))
    return np.fft.irfft(np.fft.rfft(x)*np.exp(-2*np.pi**2*k*k*sigma*sigma),n=len(x))

def extend(a,points,faces):
    # Every side is constructed independently from the finished sleeves.
    mat,o=a['mat'],a['o']; side=a['side']
    cut=Cutter(points,faces,mat[-1],o)
    def sections(s):
        return [z for z in cut.loops(s) if side*z['world'][1]>.117]
    x=a['q'][a['loop']]
    N=len(x)
    t0=np.unwrap(np.arctan2(x[:,1],x[:,0]))
    r0=np.linalg.norm(x[:,:2],axis=1)
    s0=x[:,2]
    assert np.all(np.diff(t0)>0)
    # Preserve the true tangent of the old lining at the junction.
    ref=np.arange(1024)*TAU/1024
    der=(radial(sections(.021)[1],ref)-radial(sections(.018)[1],ref))/.003
    der=np.clip(smooth(der,7),-1.25,.05)
    base=smooth(radial(sections(.020)[1],ref),4)
    samples=np.arange(18,89,2)*.001
    outer=[]
    for s in samples:
        sh=sections(s)[0]
        assert np.linalg.norm(sh['center'])<.015 and .0035<sh['area']<.012
        outer.append(smooth(radial(sh,ref),7))
    outer=np.array(outer)
    # Angular field follows local folds and the original eccentricity.
    def desired(s,t):
        sk=np.asarray(s)
        ix=(sk-.018)*500
        i=np.minimum(np.floor(ix).astype(int),len(samples)-2)
        f=ix-i
        it=(t/TAU%1)*1024
        j=np.floor(it).astype(int);h=it-j
        def lookup(k):
            return outer[k,j%1024]*(1-h)+outer[k,(j+1)%1024]*h
        return .817*(lookup(i)*(1-f)+lookup(i+1)*f)
    # Keep each row registered to the corresponding seam arc; distribute progressively.
    tlin=np.arange(N)*TAU/N
    offset=(t0-tlin).mean()
    tlin+=offset
    vertices=[x];triangles=[];sizes=[N]
    def append(s,t,r):
        z=np.column_stack([r*np.cos(t),r*np.sin(t),np.broadcast_to(s,len(t))])
        i=sum(sizes)-sizes[-1];j=sum(sizes)
        n=sizes[-1];m=len(z)
        if m==n:
            ii=np.arange(n);jj=(ii+1)%n
            # Choose the shorter of the two triangulation diagonals.
            ga=(np.linalg.norm(vertices[-1][jj]-z[ii],axis=1)<=np.linalg.norm(vertices[-1][ii]-z[jj],axis=1))
            faces1=np.stack([i+ii,j+ii,np.where(ga,i+jj,j+jj)],1)
            faces2=np.stack([i+jj,np.where(ga,j+ii,i+ii),j+jj],1)
            triangles.extend((faces1,faces2))
        else:
            # Join two uniform rings of different sizes with monotone normalized angles.
            a1=b1=0;tt=[]
            while a1<n or b1<m:
                a0=i+a1%n;b0=j+b1%m
                if (a1+1)*m<=(b1+1)*n:
                    a1+=1;tt.append([a0,b0,i+a1%n])
                else:
                    b1+=1;tt.append([a0,b0,j+b1%m])
            triangles.append(np.array(tt))
        vertices.append(z);sizes.append(m)
    end=.034
    ns=22
    def curve(t,s):
        # C1 Hermite continuation between the original lining profile and the measured outer surface.
        acoord=np.interp(t,ref,base,period=TAU)
        slope=np.interp(t,ref,der,period=TAU)
        delta=end-.020
        p=np.clip((s-.020)/delta,0,1)
        rb=desired(end,t);sb=(desired(end+.001,t)-desired(end-.001,t))/.002
        return acoord+(rb-acoord)*(p*p*(3-2*p))+delta*p*(1-p)*((1-p)*slope-p*sb)+np.minimum(s-.020,0)*slope
    err0=r0-curve(t0,s0)
    tnear=tlin+smooth(t0-tlin,4.)
    for k in range(1,ns+1):
        h=k/ns
        # Even out the original irregular seam progressively, avoiding a helical shear.
        s=.020+(end-.020)*h+(s0-.020)*np.exp(-k*.225)*(1-h)
        t=t0+(tnear-t0)*(h*(2-h))
        r=curve(t,s)+err0*np.exp(-k*.6)*(1-h)
        append(s,t,r)
    for s in np.linspace(end,.067,49)[1:]:
        h=(s-end)/(.067-end)
        t=tnear+(tlin-tnear)*(h*h*(3-2*h))
        append(s,t,desired(s,t))
    # Round the closed end. This leaves the accepted hand with axial clearance.
    for j in range(1,62):
        ang=(np.pi/2)*j/62
        s=.067+.019*np.sin(ang)
        blend=np.cos(ang)
        n=N if blend>.65 else max(9,round(N*blend))
        t=offset+np.arange(n)*TAU/n
        z=desired(s,t)
        r=(z.mean()+(z-z.mean())*blend**2)*blend
        append(s,t,r)
    k=sum(sizes);rows=sizes[-1]
    cap=np.arange(k-rows,k)
    triangles.append(np.stack((cap,np.full(rows,k),np.roll(cap,-1)),1))
    verts=np.vstack([*vertices,[0.,0.,.086]])
    tri=np.vstack(triangles).astype(np.int32)
    world=(np.rint((verts@mat+o)*2**30)/2**30).astype(np.float32)
    world[:N]=points[a['seam_original']].astype(np.float32)
    assert np.array_equal(world[:N],points[a['seam_original']].astype(np.float32))
    directed,code,pair=edges(tri)
    assert len(directed)-2*len(pair)==N
    assert len(world)*2-2-N==len(tri)
    aa,bb,cc=world[tri].astype(float).transpose(1,0,2)
    normals=np.cross(bb-aa,cc-aa)
    area=np.linalg.norm(normals,axis=1)*.5
    assert area.min()>1e-13
    cent=(aa+bb+cc)/3.
    direction=(cent-o)@mat[:2].T
    sign=(normals@mat[:2].T*direction).sum(axis=1)
    print('patch',len(world),len(tri),'zero-area?',area.min(),'outward?',(sign>=0).sum())
    nt=normals/np.linalg.norm(normals,axis=1)[:,None]
    angles=np.arccos(np.clip((nt[pair[:,0]%len(tri)]*nt[pair[:,1]%len(tri)]).sum(axis=1),-1,1))
    print('normal change',np.rad2deg(np.quantile(angles,[.50,.95,.999,1.])))
    print('radial min .060',np.linalg.norm(verts[verts[:,2]<=.060,:2],axis=1).min())
    a.update(world=world,patch=tri,rows=sizes,areas=area,poly=verts)

def run():
    with INPUT.open('rb')as stream:assert hashlib.file_digest(stream,'sha256').hexdigest()==A['source_sha256']
    points,faces=load();out=[];ranges=[];v0=f0=0
    for side in (-1,1):
        a=localize(points,faces,side)
        print('local',a['name'],len(a['q']),len(a['t']))
        disconnect(a,faces)
        extend(a,points,faces)
        v1=v0+len(a['world']);f1=f0+len(a['patch'])
        ranges.append([v0,v1,f0,f1])
        out.append(a);v0=v1;f0=f1
    keep=np.ones(len(faces),bool)
    for a in out:keep[a['removed']]=False
    keep=np.flatnonzero(keep).astype(np.int32)
    verts=np.vstack([a['world'] for a in out])
    triangles=np.vstack([a['patch']+r[0] for a,r in zip(out,ranges)]).astype(np.int32)
    local=np.concatenate([np.arange(len(a['loop']))+r[0] for a,r in zip(out,ranges)]).astype('i4')
    original=np.concatenate([a['seam_original'] for a in out]).astype('i4')
    assert np.array_equal(verts[local],points[original].astype('f4'))
    assert len(keep)==len(faces)-sum(len(a['removed']) for a in out)
    assert np.all(np.diff(keep)>0)
    print('kept',len(keep),'verts',len(verts),'faces',len(triangles),'ranges',ranges)
    neighbours=np.concatenate([a['seam_neighbour'] for a in out]).astype('i4')
    with (D/'candidate.npz').open('wb')as file:
        np.savez_compressed(file,keep=keep,verts=verts,faces=triangles,ranges=np.array(ranges,dtype='i4'),seam_local=local,seam_original=original,seam_next_original=neighbours)
if __name__=='__main__':run()
