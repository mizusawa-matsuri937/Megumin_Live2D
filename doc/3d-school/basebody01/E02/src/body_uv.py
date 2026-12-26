"""E02 静态身体 UV，输入 work/cage.npz，单位 BU。
在项目根目录运行 Megumin_Live_Playground/.venv_qwen/bin/python -B doc/3d-school/basebody01/E02/src/body_uv.py
"""
from pathlib import Path
import json, hashlib
from scipy.spatial import ConvexHull
import numpy as np
from scipy.sparse import coo_matrix, bmat
from scipy.sparse.linalg import splu
from scipy.sparse.csgraph import connected_components

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "research" / "uv"


def seam_plan(parent, base_q, toe_mode="T"):
    """按 E01 K 的控制网格定缝，对应 form.py 和 feet.py 的环序。"""
    patches = np.full(len(base_q), "", dtype="U32")
    cuts = []
    def split(i, j):
        assert len(np.intersect1d(base_q[i], base_q[j])) == 2, (i,j)
        cuts.append((i, j))
    patches[:80] = "Neck_cap"
    patches[80:304] = "Neck"
    patches[304:1040] = "Trunk"
    # 后正中，以及颈口两侧沿肩峰方向的短缝。
    for i in [*range(80,400,32), *range(400,464,16), *range(464,1040,32)]:
        k = i + (8 if 400<=i<464 else 16)
        split(k-1,k)
    for i in range(304,400,32):
        split(i+7,i+8)
        split(i+23,i+24)
    for name, offset in [("L",0),("R",2752)]:
        arm, cap, end = offset+2940, offset+3756, offset+3792
        leg, foot, toe = offset+1040, offset+1832, offset+2480
        patches[arm:cap] = name+"_Arm"
        patches[cap:end] = name+"_Wrist_cap"
        for i in range(arm,cap,24):
            split(i+17, i+18)
        # 由大腿内侧接至踝上方。
        patches[leg:foot+5*24] = name+"_Leg"
        for i in range(leg,foot,24):
            split(i+17, i+18)
        for i in range(foot,foot+5*24,24):
            split(i+18, i+19)
        # 脚背和足底分开。
        for i in range(foot+5*24,toe):
            patches[i] = name+("_Dorsal" if (i-foot+5)%24 < 12 else "_Sole")
        # 趾腹中线至第九排，在趾腹与趾端交接处作 T 形短缝。
        for j in range(5):
            t=toe+j*92
            patches[t:t+92] = name+f"_Toe{j+1}"
            if toe_mode=="T":
                for i in range(t,t+8*9,8):
                    split(i+4, i+5)
                for i in range(2,8):
                    split(t+64+i,t+72+i)
            elif toe_mode=="long":
                # 对照组，单条缝延长至趾尖。
                for i in range(t,t+88,8):
                    split(i+5,i+6)
                split(t+90,t+91)
            elif toe_mode=="joined":
                # 对照组，趾背连足背且趾腹连足底。
                for i in range(t,t+88):
                    patches[i]=name+("_Dorsal" if (i-t+1)%8<4 else "_Sole")
                patches[t+88:t+92]=[name+"_Dorsal"]*2+[name+"_Sole"]*2
            else:
                raise ValueError(toe_mode)
    assert np.all(patches!="")
    keys = np.array(cuts, dtype=np.int64)
    return patches[parent], np.sort(keys,axis=1) @ np.array([len(base_q),1])


def islands(v,f,parent,base_q,toe_mode="T"):
    """断开缝边两侧的 corner 等价关系，不焊接左右侧，不拆 3D 顶点。"""
    patch, cuts = seam_plan(parent, base_q, toe_mode)
    n=len(f)*3
    next_corner = np.arange(n).reshape(-1,3)[:,[1,2,0]].ravel()
    a=f.ravel().astype(np.int64)
    b=a[next_corner]
    edge = np.minimum(a,b)*len(v)+np.maximum(a,b)
    i,j = np.argsort(edge).reshape(-1,2).T
    assert np.all((a[i]==b[j]) & (a[j]==b[i])), "输入存在开放边或绕序异常"
    p,r = i//3, j//3
    k,l = parent[p].astype(np.int64),parent[r]
    seam = (patch[p]!=patch[r]) | np.isin(np.minimum(k,l)*len(base_q)+np.maximum(k,l),cuts)
    i,j=i[~seam],j[~seam]
    ii=np.r_[i,j]
    jj=next_corner[np.r_[j,i]]
    graph=coo_matrix((np.ones(len(ii),np.int8),(ii,jj)),shape=(n,n))
    _,c=connected_components(graph.tocsr(),directed=False)
    tri=c.reshape(-1,3)
    pt=np.empty(c.max()+1,int)
    pt[c]=a
    assert np.array_equal(pt[tri],f)
    for name in np.unique(patch):
        idx=np.where(patch==name)[0]
        verts,t=np.unique(tri[idx],return_inverse=True)
        t=t.reshape(-1,3)
        yield str(name),idx, v[pt[verts]],t


def boundary(n,t):
    a=t.ravel().astype(np.int64)
    b=t[:,[1,2,0]].ravel()
    e=np.minimum(a,b)*n+np.maximum(a,b)
    keys,k,r=np.unique(e,return_index=True,return_counts=True)
    mask=k[r==1]
    assert np.all(r<=2)
    assert n-len(keys)+len(t)==1, (n,len(keys),len(t))
    assert len(np.unique(a[mask]))==len(mask)
    order={int(i):int(j) for i,j in zip(a[mask],b[mask])}
    x=int(a[mask][0]); out=[]
    while x in order:
        out.append(x)
        x=order.pop(x)
    assert x == out[0] and not order
    return np.array(out)


def metric(p,t):
    a,b,c=p[t].transpose(1,0,2)
    e=b-a
    f=c-a
    ab=np.linalg.norm(e,axis=1)
    h=np.linalg.norm(np.cross(e,f),axis=1)/ab
    x=np.einsum('ij,ij->i',e,f)/ab
    A2=ab*h
    assert A2.min()>0
    gx=np.stack([-1/ab,1/ab,np.zeros(len(t))],1)
    gy=np.stack([(x/ab-1)/h,-x/(ab*h),1/h],1)
    return gx,gy,A2


def flatten(p,t,b,steps=40):
    """保角初解，继以局部刚性迭代。对每个岛单独解带约束的稀疏方程。"""
    gx,gy,A=metric(p,t)
    def op(g):
        return coo_matrix(((g*np.sqrt(A)[:,None]).ravel(),(np.repeat(np.arange(len(t)),3),t.ravel())),
            shape=(len(t),len(p))).tocsr()
    X,Y=op(gx),op(gy)
    L=X.T@X+Y.T@Y
    S=Y.T@X-X.T@Y
    H=bmat([[L,S],[-S,L]],format="csc")
    def far(i):
        return b[np.linalg.norm(p[b]-p[i],axis=1).argmax()]
    i=far(b[0]); j=far(i)
    sel=np.array([i,j,i+len(p),j+len(p)])
    free=np.setdiff1d(np.arange(2*len(p)),sel)
    uv=np.zeros(2*len(p));uv[j]=np.linalg.norm(p[j]-p[i])
    uv[free]=splu(H[free,:][:,free].tocsc()).solve(-(H@uv)[free])
    uv=uv.reshape(2,-1).T.copy()
    uv-=uv[0]
    weight=np.sqrt(A)
    score=np.inf
    lu=splu(L[1:,1:].tocsc())
    for s in range(steps+1):
        x,y=X@uv,Y@uv
        det=cross(x,y)/A
        if s==0:
            uv*=np.sqrt(A.sum()/(A@det))
            x,y=X@uv,Y@uv
            det=cross(x,y)/A
        a,c=x[:,0]+y[:,1],x[:,1]-y[:,0]
        factor=weight/np.hypot(a,c)
        target=np.column_stack([a*factor,c*factor])
        R=target[:,[1,0]]*np.array([-1,1])
        energy=np.sum((x-target)**2+(y-R)**2)/A.sum()
        loss=(det<=0).sum()*100+energy
        if loss<score:
            best=uv.copy();score=loss
            stats=[s,float(np.sqrt(energy)),*np.quantile(det,[0,.05,.95,1])]
        if s<steps:
            uv[1:]=lu.solve((X.T@target+Y.T@R)[1:])
    best-=best.mean(0)
    return best,stats


def cross(a,b):
    return a[...,0]*b[...,1]-a[...,1]*b[...,0]


def crossings(u):
    """有序闭边界的非邻边相交或接触检测。"""
    v=np.roll(u,-1,axis=0)
    lo=np.minimum(u,v)
    hi=np.maximum(u,v)
    a,b=np.where(np.triu((lo[:,0,None]<=hi[:,0])&(hi[:,0,None]>=lo[:,0])&
        (lo[:,1,None]<=hi[:,1])&(hi[:,1,None]>=lo[:,1]),2))
    keep=b-a<len(u)-1
    a,b=a[keep],b[keep]
    def opposite(i,j):
        return cross(v[i]-u[i],u[j]-u[i])*cross(v[i]-u[i],v[j]-u[i])<=0
    return int(np.sum(opposite(a,b)&opposite(b,a)))


# 以 0.001 BU 标注各大岛包围盒下角。左右独立，以纯旋转实现两腿反向咬合。
BOARD=.824
LAYOUT={
    "Trunk":(5,5,-1), "L_Leg":(323,106,0), "R_Leg":(519,5,2),
    "L_Arm":(5,652,1), "R_Arm":(362,652,-1),
    "L_Sole":(5,494,0), "R_Sole":(76,494,0),
    "L_Dorsal":(149,493,0), "R_Dorsal":(226,493,0),
    "Neck":(149,584,1),"Neck_cap":(308,491,0),
    "L_Wrist_cap":(22,619,0), "R_Wrist_cap":(93,619,0),
}
for side,dx in (("L",722),("R",777)):
    for i,dy in enumerate((652,691,727,760,791)):
        LAYOUT[f"{side}_Toe{i+1}"]=(dx,dy,0)


def place(name,p,uv):
    """先以凸包最短包围盒定局部轴，再平移旋转。所有岛沿用同一 BU 比例。"""
    hull=uv[ConvexHull(uv).vertices]
    d=np.roll(hull,-1,axis=0)-hull
    angle=np.arctan2(d[:,1],d[:,0])
    c,s=np.cos(angle),np.sin(angle)
    rotations=np.array([[c,-s],[s,c]]).transpose(2,0,1)
    size=np.ptp(hull@rotations,axis=1)
    uv=uv@rotations[np.argmin(size.prod(1))]
    if (np.ptp(uv[:,1])>np.ptp(uv[:,0]))==(name=="Trunk"):
        uv=uv[:,[1,0]]*[-1,1]
    # 上肢与下肢的 +V 大致指向近心端，再按排布转向。
    if uv[:,1]@(p[:,2]-p[:,2].mean())<0:
        uv=-uv
    dx,dy,rot=LAYOUT[name]
    for i in range(rot%4):
        uv=uv[:,[1,0]]*[-1,1]
    return ((uv-uv.min(0)+np.array([dx,dy])*.001)/BOARD).astype(np.float32)


def inside(pt,poly):
    """奇偶法，仅用于两个边界不交时的嵌套判定。"""
    a,b=poly,np.roll(poly,-1,axis=0)
    k=(a[:,1]>pt[1])!=(b[:,1]>pt[1])
    u,v=a[k],b[k]
    x=u[:,0]+(pt[1]-u[:,1])*(v[:,0]-u[:,0])/(v[:,1]-u[:,1])
    return int(np.count_nonzero(x>pt[0])%2)


def separation(x,y):
    """双边界间最短距离，负数表示有接触、相交或发生包含。"""
    def point_segment(p,a,b):
        d=b-a
        v=p-a
        t=np.clip(np.sum(v*d,axis=1)/np.sum(d*d,axis=1),0,1)
        w=v-d*t[:,None]
        return np.sum(w*w,axis=1)
    # 粗筛远距离边时，任取两顶点距离作为有保证的上限。
    u,v=np.roll(x,-1,axis=0),np.roll(y,-1,axis=0)
    p=np.sum((x[:,None]-y)**2,axis=2).min()
    if p<=0 or inside(x[0],y) or inside(y[0],x):
        return -1.
    expanded=np.sqrt(p)+1e-12
    lo=np.minimum(x,u); hi=np.maximum(x,u)
    lo2=np.minimum(y,v)-expanded; hi2=np.maximum(y,v)+expanded
    i,j=np.where((lo[:,0,None]<=hi2[:,0])&(hi[:,0,None]>=lo2[:,0])&
        (lo[:,1,None]<=hi2[:,1])&(hi[:,1,None]>=lo2[:,1]))
    a,b,c,d=x[i],u[i],y[j],v[j]
    # 相交测试，平行共线者另由端点到线段的距离处理。
    k=cross(b-a,d-c)
    hit=(k!=0)&(cross(b-a,c-a)*cross(b-a,d-a)<=0)&(cross(d-c,a-c)*cross(d-c,b-c)<=0)
    if hit.any():
        return -1.
    return float(np.sqrt(min(point_segment(*args).min()
        for args in [(a,c,d),(b,c,d),(c,a,b),(d,a,b)])))


def tensor_stats(p,t,uv):
    gx,gy,area2=metric(p,t)
    x,y=[(g[:,None,:]@uv[t]).squeeze(1) for g in (gx,gy)]
    r=cross(x,y)
    J=np.stack([x,y],axis=1)
    sv=np.linalg.svd(J,compute_uv=False)
    return r,sv[:,0]/sv[:,1],area2*.5


def describe(r,k,a):
    def stats(x):
        return dict(zip(("min","p01","p50","p99","max"),
            map(float,np.quantile(x,[0,.01,.50,.99,1]))))
    return dict(triangles=len(a),surface_area_bu2=float(a.sum()),
        atlas_fraction=float(a@r/(BOARD**2)),flipped_or_flat=int((r<=0).sum()),
        min_signed_area_uv=float((a*r).min()/BOARD**2),relative_area_factor=stats(r),
        anisotropy=stats(k),area_rms_error=float(np.sqrt(np.average((r-1)**2,weights=a))))


def check(v,f,parent,base_q,result):
    assert result.dtype==np.float32 and result.shape==(*f.shape,2)
    assert np.isfinite(result).all()
    charts={}
    edges={}
    for name,idx,p,t in islands(v,f,parent,base_q):
        b=boundary(len(p),t)
        flat=np.empty((len(p),2))
        flat[t]=result[idx]
        assert np.array_equal(flat[t],result[idx])
        r,k,a=tensor_stats(p,t,flat*BOARD)
        edges[name]=flat[b]
        charts[name]=dict(**describe(r,k,a),boundary_segments=len(b),
            boundary_self_contacts=crossings(flat[b]),
            uv_bounds=np.stack([flat.min(0),flat.max(0)]).tolist())
    assert len(charts)==len(LAYOUT)
    gaps=[]
    for i,x in enumerate(edges):
        for y in list(edges)[:i]:
            gap=separation(edges[x],edges[y])
            gaps.append((gap,x,y))
            if gap<.004:print('CLOSE',x,y,gap)
    a_min,x,y=min(gaps)
    v0,v1,v2=result.astype(float).transpose(1,0,2)
    au=cross(v1-v0,v2-v0)*.5
    gx,gy,a2=metric(v,f)
    X,Y=[(g[:,None,:]@(result.astype(float)*BOARD)).squeeze(1) for g in (gx,gy)]
    sv=np.linalg.svd(np.stack([X,Y],axis=1),compute_uv=False)
    all_stats=describe(au*BOARD**2/(.5*a2),sv[:,0]/sv[:,1],.5*a2)
    stats=dict(input="work/cage.npz",board_bu=BOARD,chart_count=len(charts),
        atlas_edge_gap=float(min(result.min(),1-result.max())),
        island_pairs_checked=len(gaps),minimum_island_gap=a_min,nearest_pair=[x,y],
        island_contacts_or_nesting=sum(gap<=0 for gap,_,_ in gaps),
        boundary_self_contacts=sum(c['boundary_self_contacts'] for c in charts.values()),
        totals=all_stats,charts=charts)
    print(json.dumps({k:v for k,v in stats.items() if k!='charts'},indent=2))
    assert stats['atlas_edge_gap']>.004
    assert a_min>.004
    assert all_stats['flipped_or_flat']==stats['boundary_self_contacts']==0
    return stats


def main():
    inp=np.load(ROOT/'work'/'cage.npz')
    v,f,parent,base_q=inp['v'].astype(float),inp['f'],inp['parent'],inp['base_q']
    result=np.full((*f.shape,2),np.nan,dtype=np.float32)
    for name,idx,p,t in islands(v,f,parent,base_q):
        b=boundary(len(p),t)
        uv,_=flatten(p,t,b)
        result[idx]=place(name,p,uv)[t]
    stats=check(v,f,parent,base_q,result)
    outfile=OUT/'body.npz'
    np.savez_compressed(outfile,uv=result)
    assert np.array_equal(np.load(outfile)['uv'],result)
    stats['sha256']={x.name:hashlib.sha256(x.read_bytes()).hexdigest()
        for x in [ROOT/'work'/'cage.npz',outfile]}
    (OUT/'metrics.json').write_text(json.dumps(stats,indent=2)+'\n')


if __name__=='__main__':
    main()
