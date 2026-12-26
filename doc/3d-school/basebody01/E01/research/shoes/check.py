from pathlib import Path
import sys,json,numpy as np
HERE=Path(__file__).resolve().parent;E=HERE.parents[1]
sys.path.insert(0,str(E/'src'))
from hair_check import _geom
g=_geom();data=np.load(HERE/'testmesh.npz')
meta=json.load(open(HERE/'parts.json'))
meshes={k:g.Mesh(data[k+'_v'],data[k+'_f']) for k in meta}
out={}
for k,m in meshes.items():
    if k=='K':continue
    r=m.check(m,ignore_shared=True,overlap_only=True)
    if r['contacts']:print('self',k,r,flush=True)
    out[k+'/self']=r
    for q,b in meshes.items():
        if q=='K' or (q!=k and q>k):
            rr=m.check(b)
            out[k+'/'+q]=rr
            if rr['contacts']:print(k,q,rr['contacts'],np.round(rr['sample_min'],6),np.round(rr['sample_max'],6))
            elif q=='K':print(k,round(rr['distance_BU']*1000,5),np.round(rr['point_a'],5))
(HERE/'contacts.json').write_text(json.dumps(out,indent=2))
