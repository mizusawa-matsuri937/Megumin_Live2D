"""Audit waist join geometry and index-sharing across the exact retained seam."""
from waist_check import *

def seam(obj,meta):
    # Isolate all triangles incident to the replacement and a halo of original triangles.
    r=cuts_near(obj,np.asarray(meta['bounds_xyz_patch']),.004)
    patch=r.zone>=10
    assert patch.sum()==meta['added']
    triangles=r.f
    coords=r.p.astype(float)
    _,inv=np.unique(r.p,return_inverse=True,axis=0)
    ids=inv.ravel()[triangles]
    p=coords[triangles];x,y,z=p.transpose(1,0,2)
    n=np.cross(y-x,z-x)
    n/=np.linalg.norm(n,axis=1)[:,None]
    a=ids.ravel();b=np.roll(ids,-1,axis=1).ravel()
    key=np.minimum(a,b)<<32|np.maximum(a,b)
    order=np.argsort(key)
    linked=np.flatnonzero(np.diff(key[order])==0)
    assert np.min(np.diff(linked))>1
    u,v=order[linked],order[linked+1]
    assert (a[u]==b[v]).all() and (b[u]==a[v]).all()
    seam=patch[u//3]^patch[v//3];internal=patch[u//3]&patch[v//3]
    assert seam.sum()==meta['exact_oriented_boundary_matches']
    assert 2*internal.sum()+seam.sum()==3*patch.sum()
    t=triangles.ravel();tt=np.roll(triangles,-1,axis=1).ravel()
    same_id=(t[u]==tt[v])&(tt[u]==t[v])
    angle=np.degrees(np.arccos(np.clip(np.sum(n[u//3]*n[v//3],axis=1),-1.,1.)))
    def describe(mask):
        ixs=np.flatnonzero(mask)
        maxarg=ixs[angle[ixs].argmax()]
        i,j=int(u[maxarg]),int(v[maxarg])
        return dict(edges=len(ixs),index_shared=int(same_id[mask].sum()),equal_position_only=int((~same_id[mask]).sum()),
                    angle_deg_median_p95_p99_max=np.quantile(angle[mask],[.5,.95,.99,1.]).tolist(),
                    angle_over_90_degrees=int((angle[mask]>90).sum()),maximum_faces=[r.ident(i//3),r.ident(j//3)],
                    maximum_xyz=(coords[[t[i],tt[i]]]).mean(0).tolist())
    return dict(seam=describe(seam),interior=describe(internal),
        normals_backwards_in_center=int((patch & (np.abs(p[:,:,1].mean(1))<.0355) & (n[:,0]<=0)).sum()))
if __name__=='__main__':
    path=Path(sys.argv[1]).resolve()
    h=sha(path);obj,meta=assembled(path)
    result=seam(obj,meta)
    print(result)
    assert sha(path)==h
    out=D/('seam_'+h[:12]+'.json')
    out.write_text(json.dumps(dict(patch=h,join=meta,**result),indent=2)+'\n')

