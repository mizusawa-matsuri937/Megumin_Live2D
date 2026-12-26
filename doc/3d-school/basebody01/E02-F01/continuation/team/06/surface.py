"""R1 / R2 surface distance on corresponding triangles, in BU.

Every vertex and triangle centroid is a query. Unchanged samples have distance
zero by construction. The rest use a nearest-triangle query with an initial
upper bound from the matching vertex or centroid on the target mesh.
"""
from __future__ import annotations
import numpy as np


def dot(a, b):
    return np.einsum('...i,...i->...', a, b)


def squared(p, triangles):
    """Point-to-triangle distance. Inputs in double, nondegenerate faces only."""
    a,b,c = triangles.transpose(1,0,2)
    n = np.cross(b-a, c-a)
    if np.any(dot(n,n)==0):
        raise ValueError('zero-area target triangle')
    inside = np.ones(len(p), bool)
    edge_d2 = np.full(len(p), np.inf)
    for start, end in ((a,b), (b,c), (c,a)):
        edge = end-start
        w = p-start
        inside &= dot(np.cross(edge,w), n)>=0
        t = np.clip(dot(edge,w)/dot(edge,edge), 0, 1)
        gap = w-t[:,None]*edge
        edge_d2 = np.minimum(edge_d2, dot(gap,gap))
    return np.where(inside, dot(p-a,n)**2/dot(n,n), edge_d2)


def nearest(points, triangles, bound):
    """Traverse AABB groups. Never restrict a query to its own local ring."""
    low,high = triangles.min(axis=1), triangles.max(axis=1)
    centers = (low+high)*.5
    search = bound+1.e-12
    best = np.full(len(points),np.inf)
    pair_count = 0

    def visit(fids, pids):
        nonlocal pair_count
        a,b = low[fids].min(axis=0), high[fids].max(axis=0)
        # A conservative box test for distances no larger than the supplied bound.
        p = points[pids]
        r = search[pids,None]
        pids = pids[((p>=a-r) & (p<=b+r)).all(axis=1)]
        if not len(pids):
            return
        if len(fids)>32:
            axis = (b-a).argmax()
            mid = len(fids)//2
            bins = fids[np.argpartition(centers[fids,axis], mid)]
            visit(bins[:mid], pids)
            visit(bins[mid:], pids)
            return
        p = points[pids,None,:]
        r = search[pids,None,None]
        keep = ((p>=low[fids]-r) & (p<=high[fids]+r)).all(axis=2)
        i,j = np.nonzero(keep)
        if len(i):
            ids = pids[i]
            dist2 = squared(points[ids],triangles[fids[j]])
            np.minimum.at(best,ids,dist2)
            pair_count += len(i)

    if len(points):
        visit(np.arange(len(triangles)),np.arange(len(points)))
    if np.any(~np.isfinite(best)) or np.any(best>search*search):
        raise RuntimeError('nearest distance exceeded correspondence bound')
    return np.sqrt(best),pair_count


def compare(v0, v1, f):
    """Two-way sampled lower bound, continuous upper bound for identical indexing."""
    a,b = v0.astype('d'),v1.astype('d')
    s,t = a[f],b[f]
    same = (a==b).all(axis=1)
    edited = ~same
    affected = edited[f].any(axis=1)
    p = np.vstack((a[edited],s[affected].mean(axis=1)))
    q = np.vstack((b[edited],t[affected].mean(axis=1)))
    bound = np.linalg.norm(p-q, axis=1)
    directions = {}
    for key,source,target in [('r1_to_test', p,t), ('test_to_r1', q,s)]:
        dist,pairs = nearest(source, target, bound)
        directions[key] = dict(candidate_pairs=pairs,
            edited_patch_distance_BU=dict(zip(('mean','p95','max'),
                [float(dist.mean()),float(np.percentile(dist,95)),float(dist.max())]
                if len(dist) else [0.,0.,0.])))
    return dict(queries_per_direction=len(a)+len(f),edited_vertices=int(edited.sum()),
                affected_centroids=int(affected.sum()), unedited_samples_at_zero=len(a)+len(f)-len(p),
                directions=directions,
                sampled_max_BU=max(x['edited_patch_distance_BU']['max'] for x in directions.values()),
                upper_bound_all_surface_BU=float(np.linalg.norm(a-b,axis=1).max()))


def test():
    rng = np.random.default_rng(619)
    tri = np.array([[[0,0,0],[1,0,0],[0,1,0]]]*4,'d')
    p = np.array([[.5,.25,3],[2,1,0],[-1,-1,0],[.5,.5,0]],'d')
    expected = np.array([9,2,2,0])
    assert np.allclose(squared(p,tri),expected)
    assert np.allclose(squared(p,tri[:,::-1]),expected)
    cloud = rng.uniform(-1.,1.,(99,3,3))
    points = rng.uniform(-1.,1.,(32,3))
    known = np.linalg.norm(points-cloud[:len(points),1],axis=1)
    result, pairs = nearest(points,cloud,known)
    brute = [squared(np.broadcast_to(p,(len(cloud),3)),cloud).min()**.5 for p in points]
    assert np.allclose(result,brute,rtol=1.e-12,atol=1.e-14) and pairs<=len(points)*len(cloud)
    for shift in [0.,.004]:
        r = compare(tri[0],tri[0]+[0,0,shift],np.array([[0,1,2]]))
        assert abs(r['sampled_max_BU']-shift)<1.e-14
        assert abs(r['upper_bound_all_surface_BU']-shift)<1.e-14
    return dict(analytic_cases=8, brute_force_queries=32, translations=2)
