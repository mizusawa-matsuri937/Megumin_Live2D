"""Join the exact retained edge cycles to the new upper core. Each endpoint is reused."""
from cut import *
def boundary(p,t):
    de,code,pr=edges(t)
    free=np.ones(len(de),bool)
    free[pr.ravel()]=False
    idx=np.flatnonzero(free)
    tab={}
    for e in idx:
        i,j=de[e]
        assert i not in tab, ('touching loops',int(i))
        tab[i]=(j,e%len(t))
    parts={}
    while tab:
        i=next(iter(tab));first=i
        values=[];faces=[]
        while i in tab:
            values.append(i)
            i,fi=tab.pop(i)
            faces.append(fi)
        assert i==first and len(values)>=3
        values=np.asarray(values,dtype='i4');faces=np.asarray(faces,dtype='i4')
        pts=p[values]
        key=min(LOOPS,key=lambda n:np.linalg.norm(pts.mean(0)-np.array([LOOPS[n][1],LOOPS[n][2],LOOPS[n][0]])))
        assert key not in parts
        area=sum(np.cross(pts,np.roll(pts,-1,0))[:,2])/2
        if area<0:
            values=values[::-1];faces=np.roll(faces[::-1],-1)
        print('loop',key,len(values),'signed',round(float(area),6),'range',pts.min(0).round(6),pts.max(0).round(6))
        parts[key]=(values,faces)
    assert set(parts)==set(LOOPS)
    return parts

def linear(q):
    length=np.linalg.norm(np.roll(q,-1,axis=0)-q,axis=1)
    return np.r_[0.,np.cumsum(length)[:-1]]/length.sum()

def resample(v,t0,t):
    if v.ndim==1:return np.interp(t,t0,v,period=1)
    return np.column_stack([np.interp(t,t0,a,period=1)for a in v.T])

def norm(x):
    return x/np.maximum(np.linalg.norm(x,axis=-1,keepdims=True),1e-13)

def phase(q,key):
    p=np.asarray(LOOPS[key][1:3])
    angle=np.unwrap(np.arctan2(q[:,1]-p[1],q[:,0]-p[0]))
    return np.unwrap(angle)/(2*np.pi)
def flat(q):
    return q[:,:2]

def normalized(q):
    xy=flat(q)
    w=linear(xy)
    return w
def rotate_seam(q,key):
    phase0=phase(q,key)
    return np.argmin(abs((phase0%1)-.5))

def contour_params(old,new,key):
    # The angular frame is used only at the seam. A real fold can reverse its azimuth.
    a=phase(old,key);b=phase(new,key)
    ta=a-a[0];tb=b-b[0]
    assert np.min(np.diff(ta))>0 and np.min(np.diff(tb))>0
    return ta,tb

def joined_rows(a,b,sa,sb):
    """One annular strip. Follow a common increasing parameter, preserving seam at t=0."""
    i=j=0
    n,m=len(a),len(b)
    faces=[];tex=[]
    while i<n or j<m:
        ia=a[i%n];jb=b[j%m]
        # Choose the diagonal with lower normalized parameter error.
        u=sa[i] if i<n else 1.
        v=sb[j] if j<m else 1.
        du=sa[i+1] if i+1<n else 1.
        dv=sb[j+1] if j+1<m else 1.
        if j==m or (i<n and abs(du-v)<=abs(u-dv)):
            i+=1
            faces.append([ia,a[i%n],jb]);tex.append([u,du,v])
        else:
            j+=1
            faces.append([ia,b[j%m],jb]);tex.append([u,dv,v])
    return np.asarray(faces,'i4'),np.asarray(tex)
def warp(t,src,dst):
    """Monotone cubic map through a common set of placket landmarks."""
    i=np.clip(np.searchsorted(src,t,side='right')-1,0,len(src)-2)
    slopes=np.diff(dst)/np.diff(src)
    mid=2*slopes[1:]*slopes[:-1]/(slopes[1:]+slopes[:-1])
    vel=np.r_[1.,mid,1.]
    interval=src[i+1]-src[i];s=(t-src[i])/interval
    return dst[i]+(dst[i+1]-dst[i])*s*s*(3-2*s)+interval*s*(1-s)*((1-s)*vel[i]-s*vel[i+1])
def align(oa,cb,q1,q2):
    ta=normalized(oa)
    tb=normalized(cb)
    def landmarks(p,t,m):
        left,right=np.flatnonzero(m!=np.roll(m,1))
        assert left<right and m[left] and not m[right]
        heights=[]
        for sign in [-1,1]:
            ok=np.where((p[:,1]*sign>.034)&(p[:,1]*sign<.047)&(~m))[0]
            heights.append(t[ok[np.argmax(p[ok,0])]])
        return np.array([0,.30,heights[0],t[left],.499,t[right],heights[1],.70,1.])
    a1=landmarks(oa,ta,q1);a2=landmarks(cb,tb,q2)
    assert np.diff(a1).min()>.001 and np.diff(a2).min()>.001
    common=.5*(a1+a2)
    return warp(ta,a1,common),warp(tb,a2,common)
def smooth(x,k):
    s=np.fft.rfftfreq(len(x))
    return np.fft.irfft(np.fft.rfft(x,axis=0)*np.exp(-2*np.pi**2*s*s*k*k)[:,None],n=len(x),axis=0)
def slopes(points,tris,indices,uvt,n):
    # Area-weighted endpoint normals from retained triangles.
    is_near=np.zeros(len(points),bool);is_near[indices]=True
    q=tris[is_near[tris].any(axis=1)]
    a,b,c=points[q].transpose(1,0,2)
    weights=np.cross(b-a,c-a)
    order=np.argsort(indices)
    accum=np.zeros((len(indices),3))
    for j in range(3):
        sel=is_near[q[:,j]];coord=q[sel,j]
        np.add.at(accum,order[np.searchsorted(indices[order],coord)],weights[sel])
    nr=norm(accum)
    nr=resample(nr,uvt,np.arange(n)/n)
    nr=norm(smooth(nr,4.5))
    v=norm(nr[:,:2])
    return v*np.clip(-nr[:,2]/np.maximum(np.linalg.norm(nr[:,:2],axis=1),.1),-1.2,1.2)[:,None]
def build(key,ki,cut,parts,cp,ct,cz,oldp,oldf):
    chain,adj=parts[key]
    B=cp[chain];A=cut[key].astype(float)
    ai=np.roll(np.arange(len(A)),-rotate_seam(A,key))
    bi=np.roll(np.arange(len(B)),-rotate_seam(B,key))
    A=A[ai];B=B[bi]
    old_ids=cut[key+'_indices'][ai]
    new_ids=chain[bi]
    if key=='torso':
        lightold=(cut[key+'_rgb'][ai,0]>130)
        lightcore=cz[adj[bi]]==1
        ta,tb=align(A,B,lightold,lightcore)
        bright1,bright2=ta[np.flatnonzero(lightold!=np.roll(lightold,1))]
        assert np.max(abs(tb[np.flatnonzero(lightcore!=np.roll(lightcore,1))]-[bright1,bright2]))<1e-8
    else:
        ta,tb=contour_params(A,B,key)
    n=int((len(A)+len(B))*.52)
    vin=slopes(oldp,oldf,old_ids,ta,n)
    vout=slopes(cp,ct,new_ids,tb,n)
    basep=np.arange(n)/n
    meanA=A[:,2].mean();meanB=B[:,2].mean();delta=meanB-meanA
    assert np.sign(delta)==(-1 if key=='neck' else 1)
    # Surface tangents are clamped near the inner return of the two small placket folds.
    if key=='torso':
        fac=np.ones(len(basep))
        for v in [bright1,bright2]:fac*=1-.80*np.exp(-((basep-v)/.025)**2)
        vin*=fac[:,None];vout*=fac[:,None]
    steps=round(abs(delta)/.00047)
    vv=[];ff=[];uv=[];zone=[];prev=None;offset=0
    for i in range(steps+1):
        h=i/steps
        tx=ta if i<=1 else (tb if i>=steps-1 else basep)
        if i==0:q=A
        elif i==steps:q=B
        else:
            a=resample(A,ta,tx)
            b=resample(B,tb,tx)
            dv1=resample(vin,basep,tx);dv2=resample(vout,basep,tx)
            # Fade the small nonplanar component of the original seam away from it.
            z=meanA+delta*h+(a[:,2]-meanA)*(1-h)**3+(b[:,2]-meanB)*h*h
            s=np.full(len(tx),h)
            w=(s*.05+(s*s*(3-2*s))*.95)[:,None]
            dxy=.82*delta*(s*(1-s))[:,None]*((1-s)[:,None]*dv1-s[:,None]*dv2)
            xy=a[:,:2]*(1-w)+b[:,:2]*w+dxy
            q=np.column_stack((xy,z))
        idx=np.arange(len(q))+offset
        if prev is not None:
            faces,tuv=joined_rows(prev,idx,last,tx)
            prevtick=(i-1)/steps
            uvv=np.where(faces<offset,prevtick,h)
            if key=='neck':
                faces=faces[:,::-1];tuv=tuv[:,::-1];uvv=1.-uvv[:,::-1]
            ff.append(faces)
            # Independent islands in four horizontal strips, UV seam at back.
            uv.append(np.stack((.02+.96*tuv,.04+.24*ki+.18*uvv),axis=2))
            if key=='torso':
                m=tuv.mean(1)
                zone.append(((m>bright1)&(m<bright2)).astype('u1'))
            else:
                zone.append(np.full(len(faces),2 if key=='neck' else 0,dtype='u1'))
        offset+=len(q);prev=idx;last=tx;vv.append(q)
    v=np.vstack(vv).astype('f4');t=np.vstack(ff).astype('i4');tex=np.vstack(uv).astype('f4')
    # Minimal smoothing only on bridge interior, holding both original edge loops fixed.
    locked=len(A),len(v)-len(B)
    for j in range(6):
        e=np.vstack((t[:,[0,1]],t[:,[1,2]],t[:,[2,0]]))
        i0,j0=e.T
        degree=np.bincount(i0,minlength=len(v)).clip(1)
        centroid=np.column_stack([np.bincount(i0,weights=v[j0,k],minlength=len(v))/degree for k in range(3)])
        lo,hi=locked
        va,vb,vc=v[t].astype(float).transpose(1,0,2)
        fn=np.cross(vb-va,vc-va)
        vn=norm(np.column_stack([np.bincount(i0,weights=np.tile(fn[:,j],3),minlength=len(v)) for j in range(3)]))
        step=np.sum((centroid-v)*vn,axis=1)
        v[lo:hi]+=.35*step[lo:hi,None]*vn[lo:hi]
    signed=(tex[:,1,0]-tex[:,0,0])*(tex[:,2,1]-tex[:,0,1])-(tex[:,1,1]-tex[:,0,1])*(tex[:,2,0]-tex[:,0,0])
    assert signed.min()>0
    u,w,r=v[t].astype(float).transpose(1,0,2)
    cross=np.cross(w-u,r-u)
    area=np.linalg.norm(cross,axis=1)*.5
    assert area.min()>1e-13
    de,co,pairs=edges(t)
    assert 3*len(t)-2*len(pairs)==len(A)+len(B)
    pnorm=norm(cross)
    angle=np.rad2deg(np.arccos(np.clip((pnorm[pairs[:,0]%len(t)]*pnorm[pairs[:,1]%len(t)]).sum(1),-1,1)))
    print(key,'size',len(v),len(t),'area min',area.min(),'dihedral',np.quantile(angle,[.5,.95,.99,.999,1.]),'angles>80',np.count_nonzero(angle>80))
    if np.max(angle)>80:
        ids=pairs[angle>80,0]%len(t)
        print('angle loc',v[t[ids]].mean(1).min(0),v[t[ids]].mean(1).max(0))
    return dict(verts=v,faces=t,uv=tex,zone=np.concatenate(zone),old_local=np.arange(len(A)),old_original=old_ids,
                core_local=np.arange(len(v)-len(B),len(v)),core_original=new_ids)
def assemble():
    p,f,_,_=read()
    core=dict(np.load(D.parent/'records/core.npz'))
    path=D/'cut_trial.npz'
    cut=dict(np.load(path if path.exists() else D/'cut.npz'))
    ok=np.ones(len(f),bool);ok[cut['removed']]=False
    candidates=(p[:,2]>.698)&(p[:,2]<.962)
    oldf=f[ok&candidates[f].any(1)]
    cp=core['verts'].astype(float);ct=core['faces']
    parts=boundary(cp,ct)
    islands=[];ranges=[];v0=f0=0
    for i,key in enumerate(LOOPS):
        b=build(key,i,cut,parts,cp,ct,core['zone'],p,oldf)
        v1=v0+len(b['verts']);f1=f0+len(b['faces'])
        for attr in ['faces','old_local','core_local']:b[attr]=(b[attr]+v0).astype('i4')
        for attr in ['old_original','core_original']:b[attr]=b[attr].astype('i4')
        islands.append(b)
        ranges.append([v0,v1,f0,f1])
        v0=v1;f0=f1
    out={k:np.concatenate([b[k]for b in islands])for k in islands[0]}
    out['ranges']=np.array(ranges,'i4')
    assert np.array_equal(out['verts'][out['old_local']],p[out['old_original']].astype('f4'))
    assert np.array_equal(out['verts'][out['core_local']],core['verts'][out['core_original']].astype('f4'))
    print(out['ranges'],'zone',np.bincount(out['zone']))
    with (D/'trial.npz').open('wb')as fp:np.savez_compressed(fp,**out)
if __name__=='__main__':assemble()
