"""Inspect fixed R1 web windows, and the actual fifth-digit edit versus refine."""
import argparse
from pathlib import Path

import numpy as np
from audit import HERE, angle, load, local_file, qa, sig, stats, write

# local coordinates in thousandths of BU
WINDOWS = {
    'web12': ([76, -13.5, 5.5],[92,-4,17.5]),
    'web23': ([76,-4,5.5],[92,4.5,17.5]),
    'web34': ([73,4.5,5.5],[89,12,17.5]),
    'web45': ([69,12,5.5],[86,19,17.5]),
    'outer5': ([70,19,1.4],[87,23,11]),
}


def shape(v, f, q, i, j):
    p = v.astype('d')
    face = p[f]
    n = np.cross(face[:,1]-face[:,0],face[:,2]-face[:,0])
    quad = p[q]
    normal = np.cross(quad[:,2]-quad[:,0],quad[:,3]-quad[:,1])
    e = np.roll(quad,-1,axis=1)-quad
    corners = np.cross(e,np.roll(e,-1,axis=1))
    warp = angle(corners[:,:2],corners[:,2:]).max(axis=1)
    return dict(dihedral=angle(n[i],n[j]), hinge=angle(normal[i//2],normal[j//2]),
                tri_area=np.linalg.norm(n,axis=1)*.5, normal=n, warp=warp)


def inspect(side, names):
    def get(label):
        return load(local_file(label,side))
    base = get('r1')
    sign = 1 if side=='L' else -1
    scale = np.array([1000.,sign*1000.,1000.])
    origin = np.array([0,66.7 if sign==1 else 67.4,18])
    def local(v):
        return v.astype('d')*scale-origin
    r1 = local(base['v'])
    f,q,ids = base['f'],base['q'],base['ids']
    ref, bound = get('refine'), get('bound')
    tip = (bound['v']!=ref['v']).any(axis=1)
    digit = (base['parent']-648)//92
    near_tip = f[tip[f].any(axis=1)]
    fourth = f[digit==3]
    uv = bound['uvw'][q].astype('d')
    near_zero = np.maximum(np.maximum(uv.min(1), -uv.max(1)),0.)[:,:2]
    halo = ((near_zero**2.71).sum(1)<=1.16**2.71)&(uv[:,:,2].max(1)>0)
    nail_ids = np.unique(q[halo])
    rim,edges,i,j = qa.rim_and_inner(f,len(r1))
    midpoint = r1[edges].mean(1)
    fixed = {}
    for name,(lo,hi) in WINDOWS.items():
        def inside(p):
            return ((p>=lo)&(p<hi)).all(axis=1)
        e = inside(midpoint)
        fixed[name] = (e,e & (i//2!=j//2),inside(r1[f].mean(axis=1)),inside(r1[q].mean(axis=1)))
    def metrics(v):
        return shape(v,f,q,i,j)
    source = metrics(base['v'])
    a = metrics(bound['v'])['dihedral']
    results = {}
    for label in names:
        data = get(label)
        v = data['v']
        for key in ('ids','f','q','parent','faces'):
            if key in data:
                assert np.array_equal(base[key],data[key])
        new = metrics(v)
        b = new['dihedral']
        delta = v.astype('d')-bound['v']
        high = np.flatnonzero((a<30)&(b>=30))
        ratio = new['tri_area']/source['tri_area']
        turn = angle(new['normal'],source['normal'])
        p = local(v)
        item = dict(mesh_sha256=sig(v),regions={},
                    crossed_30_from_bound=[dict(ids=ids[edges[k]].tolist(),
                    midpoint_thousandths_BU=midpoint[k].tolist(),
                    before_deg=float(a[k]),after_deg=float(b[k])) for k in high],
                    returned_below_30_from_bound=int(((a>=30)&(b<30)).sum()),
                    tip_points=int(tip.sum()),
                    tip_max_motion_from_refine_BU=float(np.linalg.norm(v[tip].astype('d')-ref['v'][tip],axis=1).max()),
                    tip_to_fourth_y_separation_lower_bound_BU=float((p[near_tip,1].min()-p[fourth,1].max())*.001),
                    nail_region_points=len(nail_ids),nail_points_moved_from_bound=int((delta[nail_ids]!=0).any(1).sum()),
                    nail_parameters_equal_bound=all(sig(data[k])==sig(bound[k]) for k in ('nail','uvw')))
        for name,(e,h,t,u) in fixed.items():
            item['regions'][name] = dict(actual_edges=int(e.sum()),quad_edges=int(h.sum()),triangles=int(t.sum()),
                actual_hinge_deg=stats(b[e]),quad_hinge_deg=stats(new['hinge'][h]),
                edge_ge_30=int((b[e]>=30).sum()),new_ge_30=int(((a[e]<30)&(b[e]>=30)).sum()),
                warp_deg=stats(new['warp'][u]),area_ratio_vs_r1=stats(ratio[t]),
                normal_rotation_vs_r1_deg=stats(turn[t]),peak_vs_bound_BU=float(np.linalg.norm(delta[f[t]],axis=2).max()))
        results[label] = item
    return results


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('names',nargs='*',default=['r1','refine','bound','blend','lite'])
    labels = ap.parse_args().names
    output = {s:inspect(s,labels) for s in 'LR'}
    output.update(regions_thousandths_of_BU=WINDOWS,
        scope='固定使用 R1 边中点、三角形及四边形重心分区，半开区间。原共边夹角含对角线，四边面夹角用对角线叉积求法线。')
    write('regions.json',output)
    for label in labels:
        for s in 'LR':
            z = output[s][label]
            print(label,s,'nail moved vs bound',z['nail_points_moved_from_bound'],'gap',round(z['tip_to_fourth_y_separation_lower_bound_BU'],7),
                  'region, n>=30, max quad hinge, max warp, min area ratio',
                  [(k,v['edge_ge_30'],round(v['quad_hinge_deg']['max'],2),round(v['warp_deg']['max'],2),round(v['area_ratio_vs_r1']['min'],3))
                   for k,v in z['regions'].items()])
