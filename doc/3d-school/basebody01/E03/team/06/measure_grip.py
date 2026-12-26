"""N01 hand transfer and conservative infinite-rod clearance. Sources are read only."""
import resource, hashlib, sys
from study import *

def pair(part):
    L=get(part+'L')
    Lkey=get(part+'L','rod')
    R=get(part+'R')
    Lids=get(part+'L','ids')
    Rids=get(part+'R','ids')
    lo,hi,n=(118599,2002587,1875883) if part=='hand' else (0,0,561115)
    sl=np.s_[np.searchsorted(Lids,lo):np.searchsorted(Lids,lo)+n]
    sr=np.s_[np.searchsorted(Rids,hi):np.searchsorted(Rids,hi)+n]
    assert (np.diff(Lids[sl])==1).all() and (np.diff(Rids[sr])==1).all()
    full=np.sum((Lkey!=L).any(axis=1))
    assert full==np.sum((Lkey[sl]!=L[sl]).any(axis=1))
    Rkey=R.copy()
    Rkey[sr]=transfer_key(L[sl],Lkey[sl],R[sr])
    delta=np.linalg.norm(R[sr]-world(local(L[sl],'L'),'R'),axis=1)
    fit=dict(count=n,forward_left=[lo,lo+n],forward_right=[hi,hi+n],correspondence_max_BU=float(delta.max()),
             original_left_moved_points=int(full),right_moved_points=int(np.sum((Rkey!=R).any(axis=1))))
    for T,tk,side in [(L,Lkey,'L'),(R,Rkey,'R')]:
        reproduced=grip_target(T,side)
        fit['field_vs_index_'+side]=stats(np.linalg.norm(reproduced-tk,axis=1))
    return fit,L,Lkey,R,Rkey

def cylinder(test,p0,p,side):
    c,u,r,length=rod(side)
    u=u/np.linalg.norm(u)
    a,b=frame(side)[0].T[:2]
    e0=np.cross(u,a);e0/=np.linalg.norm(e0)
    e1=np.cross(u,e0)
    uv=((p.astype(float)-c) @ np.stack((e0,e1),axis=1))
    q=local(p0,side)
    fid=get(test,'faces')
    tri=get(test,'f')
    region=np.searchsorted([-.11,-.049,.016,.091],q[:,1])
    region[(q[:,2]>.4) | ((region!=4)&(q[:,2]>.332))]=5
    nearest=[dict(gap_BU=1) for _ in range(6)]
    axis_hits=0
    for start in range(0,len(tri),50000):
        f=tri[start:start+50000]
        pts=uv[f]
        nxt=pts[:,(1,2,0)]
        signs=pts[:,:,0]*nxt[:,:,1]-pts[:,:,1]*nxt[:,:,0]
        hit=(signs>0).all(axis=1)|(signs<0).all(axis=1)
        axis_hits+=int(hit.sum())
        dv=nxt-pts
        t=np.clip(-np.einsum('ijk,ijk->ij',pts,dv)/np.maximum(np.einsum('ijk,ijk->ij',dv,dv),1.e-30),0.,1.)
        e=pts+t[:,:,None]*dv
        gap=np.sqrt(np.einsum('ijk,ijk->ij',e,e).min(axis=1))-r
        gap[hit]=-r
        labels=region[f[:,0]]
        for k in np.unique(labels):
            idx=np.flatnonzero(labels==k)
            i=idx[np.argmin(gap[idx])]
            if gap[i]<nearest[k]['gap_BU']:
                nearest[k]=dict(gap_BU=float(gap[i]),original_triangle=int(fid[start+i]))
    return dict(radius_BU=r,triangles=int(len(tri)),axis_hits=axis_hits,
                minimum_BU=min(n['gap_BU'] for n in nearest),
                by_region=dict(zip(DIGITS+('palm',),nearest)))
if __name__=='__main__':
    out={'source':'E03/work/hand{L,R}.npz and glove{L,R}.npz. Real N01 static local points. Finger rotations disabled.',
         'method':'Closest projected point of each triangle to the infinite circular cylinder. Region assigned from the first rest vertex. Original triangle IDs. This bound applies to the 0.43 BU verification rod when coaxial.'}
    for part in ('glove','hand'):
        fit,l,lk,r,rk=pair(part)
        print(part,fit,flush=True)
        out[part]=fit
        for side,src,key in [('L',l,lk),('R',r,rk)]:
            d=cylinder(part+side,src,key,side)
            fit['rod_'+side]=d
            print(part,side,d,flush=True)
        out['peak_MiB']=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/2**20
        (HERE/'grip.json').write_text(json.dumps(out,indent=2)+'\n')
