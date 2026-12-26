"""H02-S cut in Blender native coordinates. Uses only E01 hand export."""
import numpy as np, json
from pathlib import Path
here=Path(__file__).resolve().parent
D=np.load(here.parents[1]/'work/hand.npz')
H=D['H']
HF=D['HF']
M={key:D[key].astype(float) for key in ['L','R']}
def section(z):
    t=H[:,2]>=z
    j=HF
    ix=np.flatnonzero((t[j[:,0]]!=t[j[:,1]])|(t[j[:,1]]!=t[j[:,2]]))
    p=j[ix]
    arr=[]
    for a,b in [(0,1),(1,2),(2,0)]:
        i=np.flatnonzero(t[p[:,a]]!=t[p[:,b]])
        k,l=H[p[i,a]].astype(float),H[p[i,b]].astype(float)
        xy=k+(l-k)*((z-k[:,2])/(l[:,2]-k[:,2]))[:,None]
        arr.extend(zip(i,xy.tolist()))
    arr.sort()
    c=np.array([x for i,x in arr]).reshape(-1,2,3)
    perimeter=float(np.linalg.norm(c[:,1]-c[:,0],axis=1).sum())
    pts=np.unique(c.reshape(-1,3).round(10),axis=0)
    xy=pts[:,:2]
    xy=xy[np.argsort(np.arctan2(*(xy-xy.mean(0))[:,::-1].T))]
    xy2=np.roll(xy,1,axis=0)
    sa=xy[:,0]*xy2[:,1]-xy[:,1]*xy2[:,0]
    area=abs(float(sa.sum()))*.5
    centroid=np.r_[.3333333333333333*((xy+xy2)*sa[:,None]).sum(0)/sa.sum(),z]
    scale=np.linalg.norm(M['L'][:3,0])
    return dict(z=float(z),ring_samples=len(xy),perimeter_BU=perimeter*scale,area_BU2=area*scale**2,bounds_BU=(np.ptp(xy,axis=0)*scale).tolist(),centroid=centroid.tolist(),**{key:(m[:3,:3]@centroid+m[:3,3]).tolist() for key,m in M.items()})
if __name__=='__main__':
    a=[section(i) for i in np.arange(.535,.708,.003)]
    k=int(np.argmin([q['area_BU2'] for q in a]))
    b=[section(t) for t in np.arange(a[k]['z']-.003,a[k]['z']+.003,.00025)]
    r=min(a+b,key=lambda q:q['area_BU2'])
    w=min(a+b,key=lambda q:q['perimeter_BU'])
    out=dict(min_area=r,min_perimeter=w,by_z=a,refine=b,wrist_reference=section(.61075798))
    for key in ['min_area','min_perimeter','wrist_reference']:print(key,out[key])
    (here/'wrist.json').write_text(json.dumps(out,indent=2)+'\n')
