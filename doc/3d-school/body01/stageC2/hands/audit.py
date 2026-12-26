"""C2-1 hand measurements. Analyze C01 in memory. All internal distances are in 0.001 BU."""
import sys, json, math, hashlib
from pathlib import Path
import numpy as np
sys.dont_write_bytecode = True
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/'stageC'/'src'))
import finger_check as fc

def unit(v):
    return np.asarray(v)/np.linalg.norm(v)

def read():
    orig=sys.argv
    try:
        sys.argv=['hand-audit','--color']
        mapped=fc.mapped_arrays()
    finally:
        sys.argv=orig
    return mapped

def make_hand(mapped,sign):
    points,tri,t,tex=mapped
    uv,img=tex
    # local window in world coordinates X forward, Y character-left and Z up.
    mask=((-sign*(points[:,2]+t[2])>.122) & (points[:,1]>.470) & (points[:,1]<.685) &
          (points[:,0]>-.078) & (points[:,0]<.141))
    tables=[]
    for start in range(0,len(tri),190000):
        a=tri[start:start+190000]
        tables.append(a[mask[a].any(1)])
    v,j=np.unique(np.concatenate(tables).ravel(),return_inverse=True)
    world=(points[v]+t)[:,[0,2,1]]*[1000, -1000,1000]
    x,back=np.unique(world,axis=0,return_inverse=True)
    idx=back.ravel()[j.ravel()].reshape(-1,3)
    keep=(idx[:,0]!=idx[:,1])&(idx[:,1]!=idx[:,2])&(idx[:,0]!=idx[:,2])
    iduv=np.floor(uv[v]%1.*img.size).astype(int)
    colors=np.asarray(img)[iduv[:,1],iduv[:,0]]
    color=np.zeros((len(x),3),int)
    np.add.at(color,back.ravel(),colors)
    color=color/np.bincount(back.ravel())[:,None]
    return x,idx[keep],color

def local_coordinates(sign,origin=(60,232,502),axis=(-.12,-.40,.91),dx=(1,0,0)):
    """Points are [transverse, dorsal, proximal], increasing toward little finger, dorsum and wrist."""
    s=unit(axis)
    w=unit(np.cross(s,dx))
    d=unit(np.cross(w,s))
    a=np.stack([w,d,s],1)*np.asarray([1,sign,1])[:,None]
    return np.asarray(origin)*[1,sign,1],a

def sectioner(p,f):
    sf=p[f,2]
    lo=sf.min(axis=1)
    hi=sf.max(axis=1)
    def section(z,open_lines=False):
        use=(lo<=z)&(z<hi)
        fa=f[use]
        live=sf[use]<=z
        ends=live!=np.roll(live,1,axis=1)
        a=fa[ends]
        b=np.roll(fa,1,axis=1)[ends]
        a,b=np.minimum(a,b),np.maximum(a,b)
        unique,rev=np.unique(a*len(p)+b,return_inverse=True)
        a,b=unique//len(p),unique%len(p)
        frac=(z-p[a,2])/(p[b,2]-p[a,2])
        xy=p[a,:2]+frac[:,None]*(p[b,:2]-p[a,:2])
        paths=[[] for _ in range(len(xy))]
        for i,j in rev.ravel().reshape(-1,2).tolist():
            paths[i].append(j)
            paths[j].append(i)
        closed=[]
        for i in sorted(range(len(paths)),key=lambda j:len(paths[j])):
            if not paths[i]: continue
            route=[i]
            while paths[route[-1]]:
                nxt=paths[route[-1]].pop()
                paths[nxt].remove(route[-1])
                route.append(nxt)
                if nxt==i: break
            if route[-1]==i or open_lines:
                closed.append(xy[route])
        return sorted(closed,key=lambda q: q[:,0].min())
    return section

def extent(q):
    return q.min(0),q.max(0)

def middle(q):
    a,b=extent(q)
    return (a+b)/2

def describe(q):
    return np.r_[middle(q),np.ptp(q,axis=0)].round(2)

def prepare(m,sign):
    x,f,c=make_hand(m,sign)
    o,a=local_coordinates(sign)
    rot=np.deg2rad(32)
    a=a@np.array([[np.cos(rot),np.sin(rot),0],[-np.sin(rot),np.cos(rot),0],[0,0,1]])
    loc=(x-o)@a
    ids=np.flatnonzero((np.linalg.norm(loc[:,:2],axis=1)<35)&(loc[:,2]<10))
    o=x[ids[np.argmin(loc[ids,2])]]
    p=(x-o)@a
    return p,f,c,o,a

def unique_edges(f):
    return np.unique(np.sort(np.concatenate([f[:,[0,1]],f[:,[1,2]],f[:,[0,2]]]),axis=1),axis=0)

def root(parent,a):
    while parent[a]!=a:
        parent[a]=parent[parent[a]]
        a=parent[a]
    return a

def merge(p,f,c,tcut=0):
    y=p[:,2]
    edges=unique_edges(f[(y[f]<72).all(1)&((p[f[:,0],:2]**2).sum(1)<42**2)])
    if tcut: edges=edges[c[edges,0].min(1)>=tcut]
    vals=np.maximum(y[edges[:,0]],y[edges[:,1]])
    ids=np.argsort(vals)
    parent=list(range(len(p)))
    size=[1]*len(p)
    birth=y.tolist()
    report=[]
    for index in ids:
        i,j=edges[index]
        a,b=root(parent,int(i)),root(parent,int(j))
        if a==b: continue
        if (birth[a],a)>(birth[b],b): a,b=b,a
        pt= i if y[i]>y[j] else j
        if min(size[a],size[b])>4 and vals[index]-birth[b]>.08:
            report.append([a,b,pt,size[a],size[b]])
        size[a]+=size[b]
        parent[b]=a
    return report

def join_depth(p,f,z):
    """Minimum maximum station for a continuous vertex/edge path in the sleeve cavity."""
    s=p[:,2]
    r=np.linalg.norm(p[:,:2]-[7,5],axis=1)
    candidate=(s>z-2.) & (s<152.) & (r<72.)
    edges=unique_edges(f[candidate[f].all(1)])
    lo=np.minimum(s[edges[:,0]],s[edges[:,1]])
    hi=np.maximum(s[edges[:,0]],s[edges[:,1]])
    crossed=edges[(lo<=z)&(z<hi)]
    at=np.where(s[crossed[:,0]]>z,crossed[:,0],crossed[:,1])
    a0=int(at[r[at].argmin()]);b0=int(at[np.abs(r[at]-35).argmin()])
    parent=list(range(len(p)))
    for index in np.argsort(hi):
        if lo[index]<z: continue
        i,j=edges[index]
        a,b=root(parent,int(i)),root(parent,int(j))
        if a!=b:
            parent[b]=a
            if root(parent,a0)==root(parent,b0):
                return max(s[i],s[j]),p[a0],p[b0],p[i if s[i]>s[j] else j]
    return None


def from_point_to_segment(X,Y):
    """Closest sampled endpoint of X to piecewise-linear Y. No simplification."""
    A=Y[:-1]
    B=Y[1:]-A
    D=np.maximum(1e-20,(B*B).sum(axis=1))
    best=(np.inf,)
    for l in range(0,len(X),100):
        sub=X[l:l+100]
        err=sub[:,None,:]-A[None,:,:]
        t=np.clip((err*B).sum(axis=2)/D,0,1)
        norm2=((err-t[:,:,None]*B)**2).sum(axis=2)
        i,j=np.unravel_index(norm2.argmin(),norm2.shape)
        if norm2[i,j]<best[0]:
            best=(norm2[i,j],sub[i],A[j]+t[i,j]*B[j])
    return math.sqrt(best[0]),best[1],best[2]

def gap(X,Y):
    a=from_point_to_segment(X,Y)
    b=from_point_to_segment(Y,X)
    return a if a[0]<=b[0] else (b[0],b[2],b[1])

def arch(q):
    def at(u):
        x=q[:,0].min()+np.ptp(q[:,0])*u
        l=q[:-1]
        r=q[1:]
        crossed=(l[:,0]<x)!=(r[:,0]<x)
        l,r=l[crossed],r[crossed]
        y=l[:,1]+(r[:,1]-l[:,1])*(x-l[:,0])/(r[:,0]-l[:,0])
        return y.max()
    return at(.5)-(at(.2)+at(.8))*.5

def circumference(q):
    return np.linalg.norm(np.diff(q,axis=0),axis=1).sum()

def axial_profile(q,origin,end):
    """Collect exact local-plane polylines, clipped at a constant station."""
    runs=[]
    for line in q:
        r=line-origin
        hit=(r[:,0]<=end)&(r[:,0]>-2)&(abs(r[:,1])<20)
        for k in np.split(np.flatnonzero(hit),np.flatnonzero(np.diff(np.flatnonzero(hit))!=1)+1):
            if len(k)>1:
                pts=r[k]
                if k[0]>0:
                    before=r[k[0]-1]
                    if before[0]>end:
                        pts=np.vstack([pts[0]+(before-pts[0])*(end-pts[0,0])/(before[0]-pts[0,0]),pts])
                if k[-1]<len(r)-1:
                    after=r[k[-1]+1]
                    if after[0]>end:
                        pts=np.vstack([pts,pts[-1]+(after-pts[-1])*(end-pts[-1,0])/(after[0]-pts[-1,0])])
                runs.append(pts)
    return runs

def localized_uv(mapped,sign,origin,A):
    """Total UV area in pixel units before overlap, based on face centroids."""
    points,faces,t,tex=mapped
    uv,image=tex
    rows=[]
    gate=(-sign*(points[:,2]+t[2])>.16)&(points[:,1]>.47)&(points[:,1]<.62)&(points[:,0]>.01)
    for start in range(0,len(faces),150000):
        chunk=faces[start:start+150000]
        rows.append(chunk[gate[chunk].all(1)])
    idx=np.concatenate(rows)
    loc=((points[idx]+t)[:,:,[0,2,1]]*[1e3,-1e3,1e3]-origin)@A
    mid=loc.mean(axis=1)
    inside=(np.linalg.norm(mid[:,:2],axis=1)<37)&(mid[:,2]<=90)
    fd=idx[inside]
    tri=uv[fd].astype(float)*image.size
    da=tri[:,1]-tri[:,0]
    db=tri[:,2]-tri[:,0]
    pix=np.abs(da[:,0]*db[:,1]-da[:,1]*db[:,0])/2
    return dict(faces=len(fd),texel_area=pix.sum(),uv_percent=100*pix.sum()/np.prod(image.size),max_texel_triangle=pix.max())

def verify_path(p,f,c,ids):
    """Check actual paths between the chosen tips and wrist; follow only local edges."""
    keep=((p[:,:2]**2).sum(1)<37**2)&(p[:,2]<112)
    local=unique_edges(f[keep[f].all(1)])
    parent=list(range(len(p)))
    for i,j in local.tolist():
        u,v=root(parent,i),root(parent,j)
        if u!=v:
            parent[v]=u
    sample=np.flatnonzero(keep&(p[:,2]>109))
    wrist=min(sample,key=lambda v:np.linalg.norm(p[v,:2]-[7,5]))
    assert all(root(parent,i)==root(parent,wrist) for i in ids)
    assert c[wrist,0]<115
    return {'wrist_seed_local':p[wrist],'wrist_seed_rgb':c[wrist], 'tip_seed_count':len(ids)}

def sensitivity(p,f,c):
    """Perturb the station orientation and recompute the middle–ring gap."""
    out=[]
    for dim,deg in ((0,-4),(0,4),(1,-4),(1,4)):
        rot=np.eye(3)
        theta=np.deg2rad(deg)
        rot[dim,dim]=rot[2,2]=np.cos(theta)
        rot[dim,2]=np.sin(theta)
        rot[2,dim]=-np.sin(theta)
        points=p@rot
        major=[q for q in merge(points,f,c) if min(q[-1],q[-2])>1000]
        assert len(major)==4
        anchor=points[major[0][0]].copy()
        points-=anchor
        ring=next(i for i,j in enumerate(major) if 7.<points[j[1],0]<16.)
        sl=sectioner(points,f)(34.)
        assert len(sl)==4
        out.append(dict(in_plane=['width','depth'][dim],degrees=deg,gap_at_34=gap(sl[1],sl[2])[0],
                        middle_ring_join_s=points[major[ring][2],2]))
    return out

def rounded(v):
    if isinstance(v,(int,np.integer)):return int(v)
    if isinstance(v,(float,np.floating)):return round(float(v),6)
    if isinstance(v,np.ndarray):return rounded(v.tolist())
    if isinstance(v,(list,tuple)):return [rounded(el) for el in v]
    if isinstance(v,dict):return {str(k):rounded(el) for k,el in v.items()}
    return v

def one_hand(m,sign):
    p,f,c,o,a=prepare(m,sign)
    world=lambda pt: (o+a@pt)/1000
    res={'origin_BU':o/1e3,'axes':{'toward_little':a[:,0],'dorsal':a[:,1],'toward_wrist':a[:,2]}}
    res['UV_s0_90']=localized_uv(m,sign,o,a)
    report=merge(p,f,c)
    main=[q for q in report if min(q[-1],q[-2])>1000]
    assert len(main)==4
    ids=[main[1][1],main[0][0],main[0][1],main[2][1],main[3][1]]
    assert p[ids[4],0]<p[ids[0],0]<p[ids[1],0]<p[ids[2],0]<p[ids[3],0]
    res['tips_to_glove_connected']=verify_path(p,f,c,ids)
    res['axis_sensitivity']=sensitivity(p,f,c)
    pairs=['middle-ring','index-middle','ring-little','thumb-index']
    names=['index','middle','ring','little','thumb']
    res['web_contact']={pair:{'s':p[v,2],'world_BU':world(p[v]),'vertex_base_rgb':c[v]} for pair,(_,_,v,_,_) in zip(pairs,main)}
    for t in (115,180,200):
        red=[q for q in merge(p,f,c,t) if min(q[-1],q[-2])>1000]
        res['connected_above_red_'+str(t)]=[{'tip_pair':[names[ids.index(x)] for x in (l,r)],'s':p[v,2]} for l,r,v,_,_ in red]
    section=sectioner(p,f)
    longitudinal=sectioner(p[:,[2,1,0]],f)
    charts={'digits':{},'transverse':{},'wrist':{}}
    zweb=[p[main[k][2],2] for k in [1,0,0,2,3]]
    res['fingers']={}
    for finger,v,web in zip(names,ids,zweb):
        tip=p[v]
        def ring(s):
            candidates=[q for q in section(s) if np.linalg.norm(middle(q)-tip[:2])<14. and np.ptp(q[:,0])>1.]
            return min(candidates,key=lambda q:abs(middle(q)[0]-tip[0]))
        pass1,pass2=ring(tip[2]+2.),ring(tip[2]+8.)
        center=middle(pass1)
        free=web-tip[2]
        dims=[np.ptp(ring(tip[2]+t*free),0) for t in (.25,.50,.85)]
        info=dict(tip_s=tip[2],tip_world_BU=world(tip),to_first_web_s=free,
                  width_thickness_at_25_50_85pct=dims,wh_2=np.ptp(pass1,0),wh_8=np.ptp(pass2,0))
        res['fingers'][finger]=info
        if finger!='thumb':
            slices=longitudinal(center[0],open_lines=True)
            profiles=axial_profile(slices,tip[[2,1]],14.)
            assert len(profiles) and max(line[:,0].max() for line in profiles)>13.99
            charts['digits'][finger]=dict(runs=profiles,w1=pass1,w2=pass2)
    res['sections']={}
    for s in (30,34,36,38,52,70,90,110,120,128,130,132,135,139):
        qset=section(s)
        if s<=38:
            qset=[q for q in qset if np.linalg.norm(middle(q))<35.]
            assert len(qset)==(3 if s==38 and sign<0 else 4)
            gaps=[gap(q,h) for q,h in zip(qset,qset[1:])]
            res['sections'][s]={'width_depth':[np.ptp(q,0) for q in qset],'pair_gap':[g[0] for g in gaps]}
            charts['transverse'][s]=dict(q=qset,gaps=gaps)
        elif s<=90:
            q=max((q for q in qset if np.linalg.norm(middle(q))<20.),key=lambda q:np.ptp(q[:,0]))
            res['sections'][s]={'palm_width_depth':np.ptp(q,0),'palm_center_BU':world(np.r_[middle(q),s]),'dorsal_arch':arch(q)}
            if s==52:
                thumb=min(qset,key=lambda q:middle(q)[0])
                res['sections'][s].update(thumb_width_depth=np.ptp(thumb,0),thumb_gap=gap(thumb,q)[0])
            charts['transverse'][s]=dict(q=qset,gaps=[])
        else:
            qset=sorted(qset,key=lambda q:-np.ptp(q[:,0]))
            res['sections'][s]={'loop_count':len(qset),'loop_wh':[np.ptp(q,0) for q in qset]}
            if s<=130:
                assert len(qset)==3
                back,wall,wrist=qset
                g=gap(wall,wrist)
                res['sections'][s].update(inner_gap=g[0],sleeve_min_wall=gap(back,wall)[0],wrist_perimeter=circumference(wrist),wrist_center_BU=world(np.r_[middle(wrist),s]))
            else:
                g=None
            charts['wrist'][s]=dict(q=qset,g=g)
    q45,q57=section(45.)[0],section(57.)[0]
    res['thumb_axis_57_to_45']=a@unit(np.r_[middle(q45)-middle(q57),-12])
    res['thumb_axis_angle_deg']=np.degrees(np.arccos(-res['thumb_axis_57_to_45']@a[:,2]))
    z,pa,pb,pc=join_depth(p,f,110)
    res['cuff_bridge']={'s':z,'world_BU':world(pc),'arm_seed_BU':world(pa),'inside_seed_BU':world(pb)}
    return rounded(res),charts


def verify_source():
    with fc.INPUT.open("rb") as file:
        sha=hashlib.file_digest(file,"sha256").hexdigest()
    assert sha=="6c7467e69b9d4dfa1a3d3dd5a92c3c8d57d93d5d6894d2f7e169d38884bd864b"
    return sha

def run():
    sha=verify_source()
    m=read()
    analyses=[one_hand(m,sign) for sign in (-1,1)]
    res={'source_sha256':sha,'units':'0.001 BU unless _BU, direction, RGB 0..255, percent or count',
        'frame':'s=0 at outermost middle fingertip, s toward forearm, width toward little finger, depth dorsally',
        'right':analyses[0][0],'left':analyses[1][0]}
    (HERE/'metrics.json').write_text(json.dumps(res,ensure_ascii=False,indent=2)+'\n')
    if "--charts" in sys.argv:
        from plot import draw
        draw(analyses, HERE)
    return res

if __name__=='__main__':
    r=run()
    for side in ('right','left'):
        h=r[side]
        print(side,h['UV_s0_90'],h['sections']['34']['pair_gap'],h['cuff_bridge']['s'])
