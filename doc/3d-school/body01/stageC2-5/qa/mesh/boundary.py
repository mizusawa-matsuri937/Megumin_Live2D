"""Read directed open edges, cyclic order and per-position fans without modifying geometry."""
from geometry_check import *
from connectivity import components

def establish(obj):
    p=obj.p
    order=np.lexsort((p[:,2],p[:,1],p[:,0]))
    first=np.r_[True,np.any(p[order[1:]]!=p[order[:-1]],axis=1)]
    idx=np.empty(len(p),'u4');idx[order]=first.cumsum()-1
    points=p[order[first]].astype(float)
    f=idx[obj.f]
    n=len(f)
    a=f.T.ravel()
    b=np.roll(f,-1,axis=1).T.ravel()
    codes=(np.minimum(a,b).astype(np.uint64)<<32)|np.maximum(a,b)
    o=codes.argsort().astype('u4')
    codes=codes[o]
    keep=np.r_[True,codes[:-1]!=codes[1:]]
    start=np.flatnonzero(keep)
    mult=np.diff(np.r_[start,len(codes)])
    assert mult.max()==2
    start2=start[mult==2]
    left,right=o[start2],o[start2+1]
    assert np.array_equal(a[left],b[right]) and np.array_equal(b[left],a[right])
    solo=o[start[mult==1]]
    key=components(len(a),np.r_[left,right],(np.r_[right,left]+n)%len(a))
    fans=a[key==np.arange(len(a))]
    ct=np.bincount(fans,minlength=len(points))
    fan_counts={int(k):int(v) for k,v in zip(*np.unique(ct,return_counts=True))}
    assert np.all(np.sort(a[solo])==np.sort(b[solo]))
    assert len(np.unique(a[solo]))==len(solo)
    edge={int(u):int(v) for u,v in zip(a[solo],b[solo])}
    loops=[]
    while edge:
        s=next(iter(edge));vertices=[s]
        while True:
            q=edge.pop(vertices[-1])
            if q==s:break
            vertices.append(q)
        pts=points[vertices]
        after=np.roll(pts,-1,axis=0)
        delta=after-pts
        length=np.linalg.norm(delta,axis=1)
        area=np.cross(pts,after).sum(0)/2
        center=pts.mean(0)
        row=dict(size=len(vertices),min=pts.min(0).tolist(),max=pts.max(0).tolist(),mean=center.tolist(),
                 signed_area_xyz=area.tolist(),perimeter=float(length.sum()),
                 edge_lengths_min_median_max=np.quantile(length,[0,.5,1]).tolist())
        if np.ptp(pts[:,2])<1e-7:
            row.update(direction_seen_from_positive_z='CCW' if area[2]>0 else 'CW')
        loops.append(row)
    return dict(edges=len(start),boundary_edges=len(solo),loops=sorted(loops,key=lambda o:(o['mean'][2],o['mean'][1])),fans_per_position=fan_counts)

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('path',type=Path)
    cfg=ap.parse_args()
    path=cfg.path.resolve();h=sha(path)
    obj=load_npz(path,path.stem)[path.stem]
    result=establish(obj)
    assert sha(path)==h
    print('Boundary edges and fan counts',result['boundary_edges'],result['fans_per_position'])
    for q in result['loops']:print(q['size'],q['min'],q['max'],q.get('direction_seen_from_positive_z'),q['perimeter'])
    (D/(path.stem+'_boundary_'+h[:10]+'.json')).write_text(json.dumps(dict(sha256=h,**result),indent=2)+'\n')

