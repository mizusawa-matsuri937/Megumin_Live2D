"""Segment the C25 host by shared edges, geometric ridges, albedo and side."""
import numpy as np
from scipy.sparse import coo_matrix
from surface import comp
from scipy.sparse.csgraph import maximum_flow,breadth_first_order
KEYS=np.array(['skin','stocking','wrap','wrap_edge','boot','boot_cuff','lace','sole','boot_inner'])
SKIN,STOCK,WRAP,WRAP_EDGE,BOOT,CUFF,LACE,SOLE,INNER=range(len(KEYS))
def bind(data):
    global ids,v,t,c,i,j,e,f,p,x,y,z,r,g,b,ne,ell,clr,area,n
    ids,v,t,c,i,j,e,f,p=(data[k] for k in 'ids v t c i j e f p'.split())
    x,y,z=p.T;r,g,b=c.astype(np.float32).T
    tri=v[t]
    n=np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0])
    area=np.linalg.norm(n,axis=1)
    n/=np.maximum(area,1e-16)[:,None]
    ne=np.linalg.norm(n[i]-n[j],axis=1)
    ell=np.linalg.norm(v[e]-v[f],axis=1)
    clr=np.linalg.norm(c[i].astype(np.float32)-c[j],axis=1)
def cut(region,score,w=1.2,geo=.19,contrast=16,dist=None):
    idx=np.flatnonzero(region)
    sub=np.full(len(t),-1,'i');sub[idx]=np.arange(len(idx))
    use=region[i]&region[j];ii=sub[i[use]];jj=sub[j[use]]
    sep=ell[use]/np.mean(ell[use])
    weight=w*sep.clip(.27,2.1)*(.17+.83*np.exp(-((ne[use]/geo)**2+(clr[use]/contrast)**2)))
    if dist is not None:weight*=dist[use]
    weight=np.round(weight*70).astype('i')
    # Positive evidence connects the source with the face.
    val=score[idx];scale=(area[idx]/np.mean(area[idx])).clip(.35,1.8)
    unary=np.round(np.abs(val)*scale*70).astype('i')
    source=len(idx);sink=source+1;B=np.arange(source,dtype='i')
    a=np.r_[ii,jj,np.where(val>=0,source,B)]
    h=np.r_[jj,ii,np.where(val>=0,B,sink)]
    mat=coo_matrix((np.r_[weight,weight,unary],(a,h)),shape=(source+2,source+2)).tocsr()
    mat.eliminate_zeros()
    res=mat-maximum_flow(mat,source,sink).flow;res.eliminate_zeros()
    reach=breadth_first_order(res,source,directed=True,return_predecessors=False)
    mask=np.zeros(len(p),bool); mask[idx[reach[reach<source]]]=True
    return mask
def choose(mask,k=2,minimum=0):
    lbl=comp(len(t),i,j,mask)
    counts=np.bincount(lbl[mask]); seeds=np.argsort(-counts)[:k]
    return mask&np.isin(lbl,seeds[counts[seeds]>minimum])
def leg_mask():
    low=choose(z<.529)
    high=(z>.522)&(z<.642)&(abs(y)<.109)&(x>-.041)
    # The brown hem and pink fabric border different sides of this seam.
    score=np.minimum.reduce([(r-163)/48, (g-b-2)/12, (r-g-28)/22]).clip(-1.3,1.3)
    skin=cut(high,score,w=2.25,geo=.21,contrast=27)
    leg=choose(low|skin)
    assert (z[leg]<.54).any() and (z[leg]>.616).any()
    return leg
