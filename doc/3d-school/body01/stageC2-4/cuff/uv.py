"""Optional area-balanced per-vertex charts for the two separate lining material islands."""
import numpy as np
from pathlib import Path
import json,sys
sys.dont_write_bytecode=True
D=Path(__file__).resolve().parent
p=np.load(D/'body.npz')
val=json.loads((D/'validation.json').read_text())
UV=np.empty((len(p['verts']),2),dtype='<f4')
for j,(v0,v1,f0,f1) in enumerate(p["ranges"]):
    k='RL'[j]
    x=p['verts'][v0:v1].astype(float)
    t=p['faces'][f0:f1]-v0
    m=val[k];n=m['seam_edges']
    dirs=(x-np.array(m['origin']))@np.array(m['frame_UVN'])[:2].T
    dirs[:-1]/=np.linalg.norm(dirs[:-1],axis=1)[:,None]
    dirs[:,1]*=-1
    sizes=[n]*71
    for i in range(1,62):
        blend=np.cos((np.pi/2)*i/62)
        sizes.append(n if blend>.65 else max(9,round(n*blend)))
    sizes.append(1)
    assert sum(sizes)==len(x)
    row=np.repeat(np.arange(len(sizes)),sizes)
    a,b,c=x[t].transpose(1,0,2)
    area=np.linalg.norm(np.cross(b-a,c-a),axis=1)*.5
    steps=np.bincount(row[t].min(1),weights=area)
    radius=np.sqrt(np.r_[steps[::-1].cumsum()[::-1],0]/area.sum())
    uv=np.array([.25+.5*j,.5])+.232*dirs*radius[row,None]
    UV[v0:v1]=uv
    a,b,c=UV[v0:v1][t].astype(float).transpose(1,0,2)
    d=b-a;e=c-a
    area2=(d[:,0]*e[:,1]-d[:,1]*e[:,0])*.5
    rat=area2/area/(area2.sum()/area.sum())
    print(k,'signed min',area2.min(),'nonpositive',np.count_nonzero(area2<=0),'relative area scale percentiles',np.round(np.quantile(rat,[0,.05,.5,.95,1]),4),'total',np.round(area2.sum(),4))
    assert np.all(area2>0)
    assert np.all((uv>=0)&(uv<=1))
np.save(D/'lining_uv.npy',UV,allow_pickle=False)
