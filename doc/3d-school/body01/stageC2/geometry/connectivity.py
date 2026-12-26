"""C01 exact edge-sharing check. No remesh and no tolerance. Reads only the compatible GLB."""
import hashlib
from pathlib import Path
import json, sys
import numpy as np
sys.dont_write_bytecode=True
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parents[1]/"stageC"/"src"))
from finger_check import mapped_arrays,INPUT

def data(local=False):
    with INPUT.open("rb") as f:
        sha=hashlib.file_digest(f,"sha256").hexdigest()
    assert sha=="6c7467e69b9d4dfa1a3d3dd5a92c3c8d57d93d5d6894d2f7e169d38884bd864b"
    p,f,t,_=mapped_arrays()
    o=np.lexsort((p[:,2],p[:,1],p[:,0]))
    unique=np.r_[True,(p[o[1:]]!=p[o[:-1]]).any(axis=1)]
    gid=np.empty(len(o),dtype=np.uint32)
    gid[o]=unique.cumsum()-1
    xyz=(p[o[unique]].astype(float)+(0. if local else t))[:,(0,2,1)] * [1,-1,1]
    g=gid[f]
    nonflat=np.ones(len(f),dtype=bool)
    for n in range(0,len(f),160000):
        a,b,c=xyz[g[n:n+160000].T]
        nonflat[n:n+len(a)]=(np.cross(b-a,c-a)!=0).any(axis=1)
    return f,g,nonflat,xyz,sha

def components(n,u,v):
    root=np.arange(n,dtype=np.uint32)
    while len(u):
        np.minimum.at(root,np.maximum(u,v),np.minimum(u,v))
        while True:
            rr=root[root]
            if np.array_equal(rr,root):break
            root=rr
        u,v=root[u],root[v]
        mask=u!=v
        u,v=u[mask],v[mask]
    return root

def edge_graph(faces,check_fans=False):
    n=len(faces)
    key=np.empty((3,n),dtype=np.uint64)
    for i in range(3):
        a,b=faces[:,i],faces[:,(i+1)%3]
        key[i]=(np.minimum(a,b).astype(np.uint64)<<32) | np.maximum(a,b)
    key=key.ravel()
    perm=np.argsort(key).astype(np.uint32)
    key=key[perm]
    start=np.r_[0,1+np.flatnonzero(key[:-1]!=key[1:])]
    m=np.diff(np.r_[start,len(key)])
    histogram={int(k):int(v) for k,v in zip(*np.unique(m,return_counts=True))}
    assert max(histogram)<=2
    pair=key[:-1]==key[1:]
    a=perm[:-1][pair]
    b=perm[1:][pair]
    open_faces=perm[start[m==1]]%n
    del key,perm,pair,start,m
    bad=0
    for i in range(0,len(a),250000):
        def direction(idx):
            row, col=idx%n,idx//n
            return faces[row,col]<faces[row,(col+1)%3]
        bad+=int(np.sum(direction(a[i:i+250000])==direction(b[i:i+250000])))
    if check_fans:
        # With opposed halfedge pairs, the next corner around a vertex is
        # the next halfedge in the opposite face. Distinct orbits are distinct fans.
        assert histogram=={2:len(a)} and not bad
        successor=np.empty(3*n,dtype=np.uint32)
        successor[a]=(b+n)%(3*n);successor[b]=(a+n)%(3*n)
        vtx=faces.T.ravel()
        assert np.array_equal(vtx,vtx[successor])
        degree=np.bincount(vtx)
        m=np.arange(3*n,dtype=np.uint32)
        span=1
        while span<degree.max():
            np.minimum(m,m[successor],out=m)
            successor=successor[successor]
            span*=2
        assert np.array_equal(m,m[successor])
        reps=m==np.arange(3*n,dtype=np.uint32)
        fans=np.bincount(vtx[reps],minlength=len(degree))
        fan_hist={int(k):int(v) for k,v in zip(*np.unique(fans,return_counts=True))}
        share_pairs=int((degree*(degree-1)).sum()//2-2*len(a))
        del successor,vtx,m,degree,reps,fans
    groups=components(n,a%n,b%n)
    roots,sizes=np.unique(groups,return_counts=True)
    boundaries,counts=np.unique(groups[open_faces],return_counts=True)
    stats=dict(faces=n,edge_incidence=histogram,incompatible_winding_pairs=bad,
               components=len(roots),with_boundary=len(boundaries),
               closed_edge_components=len(roots)-len(boundaries),largest_faces=sorted(map(int,sizes),reverse=True)[:10])
    if check_fans:stats.update(fans_per_position=fan_hist,pairs_sharing_only_one_position=share_pairs)
    return stats,groups

def check_uv():
    restore="--color" not in sys.argv
    if restore:sys.argv.append("--color")
    p,f,t,(uv,img)=mapped_arrays()
    if restore:sys.argv.remove("--color")
    o=np.lexsort((uv[:,1],uv[:,0],p[:,2],p[:,1],p[:,0]))
    same=(p[o[1:]]==p[o[:-1]]).all(1)
    changed=(uv[o[1:]]!=uv[o[:-1]]).any(1)
    return dict(excess_records_over_xyz=int(same.sum()),extra_uvs_for_existing_xyz=int((same&changed).sum()),
                repeated_xyz_uv=int((same&~changed).sum()),xyz_with_multiple_uvs=len(np.unique(p[o[1:][same&changed]],axis=0)))

def main():
    f,g,good,p,sha=data()
    report=dict(sha256=sha,vertices=int(f.max())+1,exact_xyz=len(p),zero_area=int((~good).sum()))
    report["uv_records"]=check_uv()
    for name,mesh in (("raw_indices",f),("nonflat_indices",f[good]),("nonflat_exact_xyz",g[good])):
        stats,groups=edge_graph(mesh,name=="nonflat_exact_xyz")
        report[name]=stats
        print(name,stats,flush=True)
    roots,counts=np.unique(groups,return_counts=True)
    details=[]
    for group in roots[np.argsort(-counts)[:24]]:
        subs=mesh[groups==group]
        ids=np.unique(subs)
        volume=0.
        for i in range(0,len(subs),200000):
            a,b,c=p[subs[i:i+200000].T]
            volume+=float((a*np.cross(b,c)).sum())/6
        detail=dict(faces=len(subs),vertices=len(ids),min=p[ids].min(0).round(8).tolist(),
                    max=p[ids].max(0).round(8).tolist(),signed_volume=round(volume,12))
        if stats["with_boundary"]==0:
            detail["euler"]=len(ids)-len(subs)//2
        details.append(detail)
    report['largest_exact_groups_blender']=details
    print(details[:7])
    import resource
    print("Peak RSS",resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    D.joinpath('connectivity.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')

if __name__=='__main__':main()

