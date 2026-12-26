"""Upper bound on direct panel illumination over exported A01 head samples."""
from pathlib import Path
import numpy as np
import json
here=Path(__file__).resolve().parent
assembly=here.parents[1]
def coverage():
    t=json.load(open(assembly/'records/transforms.json'))
    r=json.load(open(here/'extended.json'))
    v=np.load(assembly/'work/head_all.npy',mmap_mode='r')
    output={}
    for stage,M in t.items():
        m=np.array(M); V=v@m[:3,:3].T+m[:3,3]
        output[stage]={}
        for name,z in [('Apron fill',0),('Train fill',0),('Train fill',-.060)]:
            l=np.array(r['light'][name]['m']); l[2,3]+=z
            d=(V-l[:3,3])@l[:3,2]
            output[stage][f'{name}, offset {z}']={
                'exposed_max_Z':float(V[d<0,2].max()),
                'front_vertices_Z_ge_0.95_X_gt_0.077':int(np.sum((d<0)&(V[:,2]>=.95)&(V[:,0]>.077))),
                'all_vertices_Z_ge_0.95':int(np.sum((d<0)&(V[:,2]>=.95))),
            }
    return output
if __name__=='__main__':
    print(json.dumps(coverage(),indent=2))
