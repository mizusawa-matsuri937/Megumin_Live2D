"""Independent local regression after applying 05-topology/web.npz to work/fine."""
import argparse
import json
from hashlib import sha256

import numpy as np
from scipy.spatial import cKDTree
from audit import HERE, require, load, local, audit_side, bilateral


def intersections(v, f, changed):
    # Only candidate pairs with at least one altered triangle are relevant.
    # Shared vertices are deliberately excluded. The complete audit also
    # verifies neighboring pairs on the actual reopened tessellation.
    triangles = v[f]
    affected = np.flatnonzero(changed[f].any(1))
    lo, hi = triangles.min(1), triangles.max(1)
    roi = (lo <= hi[affected].max(0)).all(1) & (hi >= lo[affected].min(0)).all(1)
    candidates = np.flatnonzero(roi)
    center = (lo + hi) * .5
    radius = np.linalg.norm(hi - center, axis=1)
    tree = cKDTree(center[candidates])
    hits = tree.query_ball_point(center[affected], radius[affected] + radius[candidates].max() + 1.e-11)
    i = np.repeat(affected, [len(h) for h in hits])
    j = candidates[np.concatenate(hits)]
    close = (lo[i] <= hi[j]).all(1) & (hi[i] >= lo[j]).all(1)
    pairs = np.unique(np.sort(np.c_[i[close],j[close]], axis=1), axis=0)
    unrelated = ~(f[pairs[:,0],:,None] == f[pairs[:,1],None,:]).any(axis=(1,2))
    i, j = pairs[unrelated].T
    a, b = triangles[i], triangles[j]
    first, second = np.roll(a, 1, 1)-a, np.roll(b, 1, 1)-b
    n0, n1 = (np.cross(t[:,0],t[:,1]) for t in (first,second))
    axes = np.concatenate([n0[:,None],n1[:,None],np.cross(first[:, :,None], second[:,None]).reshape(-1,9,3),
                           np.cross(first,n0[:,None]),np.cross(second,n1[:,None])], axis=1)
    axes /= np.maximum(np.linalg.norm(axes,axis=2,keepdims=True),1.e-30)
    l = np.einsum('nai,nbi->nab',a,axes)
    r = np.einsum('nai,nbi->nab',b,axes)
    gap = np.maximum(l.min(1)-r.max(1),r.min(1)-l.max(1))
    overlap = np.max(gap, axis=1) <= 1.e-11
    require(not overlap.any(), f"Possible self contact {np.c_[i[overlap],j[overlap]][:5]}")
    return dict(changed_faces=len(affected), nonshared_aabb_pairs=len(i), possible_contacts=int(overlap.sum()))


def spans(v, f, axis, levels):
    a = v[f.ravel()]
    b = v[np.roll(f,1,1).ravel()]
    keep = a[:,axis] < b[:,axis]
    a, b = a[keep], b[keep]
    low, high = np.searchsorted(levels,a[:,axis]), np.searchsorted(levels,b[:,axis])
    counts = high-low
    e = np.repeat(np.arange(len(counts)),counts)
    i = np.arange(len(e)) + np.repeat(low-counts.cumsum()+counts,counts)
    u = (levels[i]-a[e,axis])/(b[e,axis]-a[e,axis])
    x = a[e]+(b[e]-a[e])*u[:,None]
    lower = np.full((len(levels),3),np.inf)
    upper = -lower
    np.minimum.at(lower,i,x)
    np.maximum.at(upper,i,x)
    require(np.isfinite(lower).all(), "Empty silhouette cut")
    return np.column_stack((lower,upper))


def check(lock_lateral=False, selected=False):
    label = 'web_locked' if lock_lateral else 'web'
    delta = np.load(HERE/(label+'.npz'))
    report = json.loads((HERE/(label+'.json')).read_text())
    base = {s: load('work/',s) for s in 'LR'}
    original = {s: load(report['prefix'],s) for s in 'LR'}
    if selected:
        require(lock_lateral, 'Selected model uses the support-locked web patch')
        corrected = {s: load('work/selected',s) for s in 'LR'}
    else:
        corrected = {s: dict(original[s], v=original[s]['v'] + delta[s]) for s in 'LR'}
    result = dict(source=report['prefix'], web_sha256=sha256((HERE/(label+'.npz')).read_bytes()).hexdigest(),
                  scope="Only changed triangles versus nonshared neighbors. Pixel reports are geometric scanline extents.",
                  bilateral=bilateral(base,corrected))
    for side in 'LR':
        g, cur, prior = base[side], corrected[side], original[side]
        require(prior['sha256'] == report[side]['input_sha256'],'Input changed')
        d = audit_side(side,g,cur,None,False)
        p, v = local(prior['v'], side), local(cur['v'], side)
        changed = np.any(p != v, axis=1)
        modified_web = (delta[side] != 0).any(1)
        require(not modified_web[p[:,2] <= .0017].any(), 'Altered contact strip')
        require(not modified_web[prior['uvw'][:,2] > 0].any(), 'Altered nail gate')
        if lock_lateral:
            lateral = np.load(HERE.parent/'06-contact/lateral.npz')[side]
            heel = np.load(HERE.parent/'03-surface/sole.npz')[side]-np.load(HERE.parent/'03-surface/satin.npz')[side]
            require(not np.any(modified_web & np.any((lateral!=0)|(heel!=0),axis=1)), 'Patch overlap')
        if selected:
            crest = np.load(HERE.parent/'04-toes/crest.npz')[side]
            merged = prior['v'] + delta[side] + heel + crest
            merged[merged[:,2] < .01800001,2] = .018
            require(np.array_equal(cur['v'],merged), 'Selected coordinates differ from merged patches')
            require(np.array_equal(cur['uvw'],prior['uvw']), 'Changed nail field')
        q, f = g['q'], g['f']
        other = q[:,[1,2,3,1,3,0]].reshape(-1,3)
        # 0.00025 BU per source pixel, four subpixel levels per pixel.
        z = np.arange(.00008,.19,.0000625)
        x = np.arange(.068,.09,.0000625)
        h = np.abs(spans(v,f,2,z)-spans(p,f,2,z))/.00025
        w = np.abs(spans(v,f,0,x)-spans(p,f,0,x))/.00025
        result[side] = dict(base_split=intersections(v,f,changed), other_split=intersections(v,other,changed),
                            static_baseline_flips=d['surface']['alternate_flip_count'],
                            all_top_19_change_BU=d['topology']['max_top_19_shift_BU'],
                            changed_points=int(changed.sum()), changed_min_z_BU=float(v[changed,2].min()),
                            front_back_max_row_delta_px=float(h[:,[1,4]].max()),
                            inner_max_row_delta_px=float(h[:,[0,3]].max()),
                            inner_max_column_delta_px=float(w[:,[2,5]].max()),
                            fixed_nail_gate_points=int(((prior['uvw'][:,2] > 0) & ~changed).sum()))
        if selected:
            result[side].update(sample_sha256=cur['sha256'],
                                web_crest_overlap=int((modified_web & np.any(crest!=0,1)).sum()))
    print(json.dumps(result,indent=2))
    if selected:
        label='selected'
    (HERE/(label+'_check.json')).write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--lock-lateral', action='store_true')
    parser.add_argument('--selected', action='store_true')
    args = parser.parse_args()
    check(args.lock_lateral, args.selected)
