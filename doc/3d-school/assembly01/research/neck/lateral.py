"""Measure C26B, first fit, and final side contours in the orthographic jaw view."""
import json
import numpy as np
from fit import BASE, LOW, HIGH, part, normals
from sections import cut
from verify import jaw_ring

def main():
    v,f,vid,_,_=part('body01',LOW,HIGH)
    candidates=[v]
    for file in ('patch1.npz','patch2.npz'):
        p=np.load(BASE/file)
        b=v.copy()
        b[np.searchsorted(vid,p['ids'])]=p['v']
        candidates.append(b)
    _,p1,p2=candidates
    moved=np.any(p1!=p2,axis=1)
    u,g,_,fi,_=part('head',LOW,HIGH)
    from fit import WORK
    jaw=g[np.load(WORK/'head_hair.npy')[fi]<=.5]
    identical=np.array_equal(jaw_ring(p1,f,u,jaw)[1],jaw_ring(p2,f,u,jaw)[1])
    assert identical and np.array_equal(p1[:,[0,2]],p2[:,[0,2]])
    report=dict(extra_adjusted_vertices=int(moved.sum()),only_y=True,identical_contact_ring=identical,
        side_bounds_BU=[p2[moved].min(0).tolist(),p2[moved].max(0).tolist()],
        max_abs_y_BU=float(np.max(np.abs(p1-p2))),
        jaw_camera={'target_Z':.941,'scale':.159,'diagnostic_height_px':1040},
        profiles=[])
    for z in sorted(set([.948]+[float(round(x,6)) for x in np.arange(.942,.958,.0005)])):
        item={'z_BU':z,'row_px':520-(z-.941)*1040/.159}
        for key,b in zip(['C26B','patch1','patch2'],candidates):
            s=cut(b,f,2,z)[0].reshape(-1,3)
            lo,hi=float(np.min(s[:,1])),float(np.max(s[:,1]))
            item[key]=dict(min_Y=lo,max_Y=hi,abs_span_difference_BU=abs(lo+hi),
                character_left_edge_px=520+hi*1040/.159)
        report['profiles'].append(item)
    (BASE/'lateral.json').write_text(json.dumps(report,indent=2)+'\n')
    print({k:v for k,v in report.items() if k!='profiles'})
    print(next(r for r in report['profiles'] if r['z_BU']==.948))

if __name__=='__main__':
    main()
