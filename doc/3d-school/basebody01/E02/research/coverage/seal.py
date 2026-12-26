"""Protect any control patch with a potential direct path to an opening.
All angles and points are in A03 world space. Geometric tests are performed
on the true triangle normals, before using the screen-space sampling check.
"""
from derive import E,here,BITS,init,digest
import numpy as np,json

def seal():
    base,limits=init(write=False)
    data=np.load(E/'work/cage.npz')
    p,v,f=data['parent'],data['v'].astype(float),data['f']
    edges=np.load(here/'edges.npz')
    extra={};results={}
    for k,bit in BITS.items():
        if k.startswith('glove'):continue
        pts=np.vstack([edges[n] for n in edges.files if n.startswith(k+'.')]).astype(float)
        eligible=(base[p,1]&bit)>0;source=p[eligible]
        a,b,c=v[f[eligible]].transpose(1,0,2)
        n=np.cross(b-a,c-a);n/=np.linalg.norm(n,axis=1)[:,None]
        # A ray facing out of a retained triangle must stay strictly on the
        # positive side of its plane. Reject the entire 32-triangle patch if a
        # single edge point can lie on that side, or within the safety buffer.
        margin=(a*n).sum(1)-np.max(n@pts.T,axis=1)
        threshold=.001
        rejected=np.unique(source[margin<=threshold])
        safe=~np.isin(source,rejected)
        extra[k]=rejected.tolist()
        results[k]=dict(source_triangles=int(eligible.sum()),edge_samples=len(pts),
              threshold_BU=threshold,accepted_triangles=int(safe.sum()),
              max_possible_margin_BU=float(margin.max()),minimum_accepted_BU=float(margin[safe].min()) if np.any(safe) else None,
              accepted_controls=np.unique(source[safe]).tolist())
        print(k,len(source),int(safe.sum()),results[k]['minimum_accepted_BU'])
    flags,_=init(extra,True)
    (here/'seal.json').write_text(json.dumps(results,indent=2)+'\n')
    return flags

if __name__=='__main__':seal()
