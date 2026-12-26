"""Optional static web fairing on E02-F01 paired local patches only."""
import argparse
import json
import numpy as np
from scipy.optimize import minimize
from scipy.spatial import cKDTree
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import dijkstra
from audit import HERE, load, local, topology, local_shape, dot, require, bilateral


def setup(g, cur, side):
    q = g['q']
    old = local(g['v'], side)
    new = local(cur['v'], side)
    _, edges, adj, common, rows = topology(q, len(new), old, new)
    root = g['parent'][::2]
    digits = [np.unique(q[(root >= 648+92*i) & (root < 740+92*i)]) for i in range(5)]
    seeds = np.concatenate([np.intersect1d(a,b) for a,b in zip(digits,digits[1:])])
    require(len(seeds) == 36, 'Unexpected web correspondence')
    graph = coo_matrix((np.ones(len(edges)),edges.T), shape=(len(new),len(new))).tocsr()
    dist = dijkstra(graph, indices=seeds, unweighted=True, min_only=True, directed=False)
    # Lock the actual contact strip, the complete nail field and every vertex
    # more than five quad edges away from the four interdigital seams.
    free = (dist <= 5) & (new[:,2] > .0017) & (cur['uvw'][:,2] == 0)
    return old, new, free, edges, adj, common, rows


def constrain(v, free, edges, quads, adj, cap=.10, hinge=29., warp=12., fidelity=.115,
              smooth=.13, fidelity_edge=.13, weight=1.0, weight_warp=1.5):
    """Minimize excess normal change in mBU. A weighted spring preserves edge length."""
    variable = np.flatnonzero(free)
    edges = edges[free[edges].any(1)]
    units = free[quads].any(1)
    adj = adj[units[adj].any(1)]
    used, remap = np.unique(adj.ravel(), return_inverse=True)
    q = quads[used]
    adj = remap.reshape(-1,2)
    rest = v[edges[:,1]] - v[edges[:,0]]
    length = np.linalg.norm(rest, axis=1)
    zero = np.zeros_like(v)
    hinge_limit = np.cos(np.radians(hinge))
    warp_limit = np.cos(np.radians(warp))

    def angles(p, grad, a, b, c, d, pairs, limit, factor):
        e, h = p[c] - p[a], p[d] - p[b]
        normal = np.cross(e, h)
        area = np.linalg.norm(normal, axis=1)[:, None]
        n = normal / area
        i, j = pairs.T
        excess = np.maximum(limit-dot(n[i], n[j]), 0)
        s = excess > 0
        value = factor * np.sum(excess**2)
        if not s.any():
            return value
        i, j = i[s], j[s]
        lam = -2 * factor * excess[s, None]
        dn = np.zeros_like(n)
        np.add.at(dn, i, lam*n[j])
        np.add.at(dn, j, lam*n[i])
        dcross = (dn - n*dot(n,dn)[:,None])/area
        de, dh = np.cross(h,dcross), np.cross(dcross,e)
        np.add.at(grad, a, -de)
        np.add.at(grad, c, de)
        np.add.at(grad, b, -dh)
        np.add.at(grad, d, dh)
        return value

    # Each of the four consecutive corners gives one oriented triangle.
    corners = np.stack([np.roll(quads[units],-i,axis=1)[:,:3] for i in range(4)],1).reshape(-1,3)
    tri_pairs = np.arange(len(corners)).reshape(-1,4)[:, [0,2,1,3]].reshape(-1,2)
    def fun(x):
        delta = zero.copy()
        delta[variable] = x.reshape(-1,3)
        p = v + delta
        grad = 2*fidelity*delta
        value = fidelity*np.sum(delta**2)
        ds = delta[edges[:,1]] - delta[edges[:,0]]
        e = rest + ds
        n = np.linalg.norm(e, axis=1)
        value += smooth*np.sum(ds**2) + fidelity_edge*np.sum(((n-length)/length)**2)
        g = 2*smooth*ds + 2*fidelity_edge*((n-length)/(n*length**2))[:,None]*e
        np.add.at(grad, edges[:,0], -g)
        np.add.at(grad, edges[:,1], g)
        value += angles(p, grad, *q.T, adj, hinge_limit, weight)
        a,b,c = corners.T
        value += angles(p, grad, a, a, b, c, tri_pairs, warp_limit, weight_warp)
        return float(value), grad[variable].ravel()
    return variable, fun, [(-cap,cap)] * (3*len(variable))


def solve(v, *args, maxiter=70, **kwargs):
    variable, fun, bounds = constrain(v, *args, **kwargs)
    x0 = np.zeros(len(variable)*3)
    e0 = fun(x0)[0]
    r = minimize(fun, x0, method='L-BFGS-B', jac=True, bounds=bounds,
                 options=dict(maxiter=maxiter, ftol=1e-9, gtol=5e-6, maxcor=7))
    result = v.copy()
    result[variable] += r.x.reshape(-1,3)
    return result, dict(iterations=int(r.nit), initial=float(e0), final=float(r.fun),
                        converged=bool(r.success), reason=str(r.message))


def brief(g, old, new, adj, common, rows):
    detail = local_shape(g, old, new, adj, common, rows)
    web = detail['regions']['toe_webs']
    return dict(global_hinge=detail['max_hinge_deg'], global_warp=detail['max_warp_deg'],
                web_hinge_p99=web['hinge_deg_p99'], web_warp=web['warp_deg_max'],
                web_tangent_min=web['tangent_min_factor'], web_tangent_max=web['tangent_max_factor'],
                web_anisotropy=web['tangent_anisotropy_max'], min_area_ratio=detail['min_area_ratio'])


def run(prefix, lock_lateral=False):
    base = {s: load('work/',s) for s in 'LR'}
    inputs = {s: load(prefix,s) for s in 'LR'}
    bilateral(base, inputs)
    o, v, free, e, adj, common, rows = setup(base['L'], inputs['L'], 'L')
    protected = np.load(HERE.parent/'06-contact/lateral.npz') if lock_lateral else None
    if lock_lateral:
        free &= (protected['L']==0).all(1)
    q = base['L']['q']
    # Keep both possible triangulations nearly isometric to the previous surface.
    springs = np.vstack((e, q[:,[0,2]], q[:,[1,3]]))
    solved, info = solve(v*1000, free, springs, q, adj, maxiter=750, fidelity=.10,
                         weight=7., hinge=24., weight_warp=9., fidelity_edge=5.5)
    require(info['converged'], 'Solver did not converge')
    displacement = np.where(free[:,None], solved/1000 - v, 0.)
    right = local(base['R']['v'], 'R')
    _, link = cKDTree(o).query(right)
    result = dict(prefix=prefix, optimizer=info, lock_lateral=lock_lateral)
    deltas = {}
    corrected = {}
    for side in 'LR':
        g, cur = base[side], inputs[side]
        o, v, allowed, e, adj, common, rows = setup(g, cur, side)
        q = g['q']
        springs = np.vstack((e, q[:,[0,2]], q[:,[1,3]]))
        d = displacement if side == 'L' else displacement[link]*[1,-1,1]
        target = (cur['v'].astype('f8') + d).astype('f4')
        delta = target - cur['v']
        require(np.array_equal(target, cur['v'] + delta), 'Precision mismatch')
        if lock_lateral:
            require(not np.any(delta[(protected[side]!=0).any(1)]), 'Moved a lateral support')
        require(not np.any(delta[~allowed]), 'Moved a protected vertex')
        b = local(target, side)
        def lengths(p):
            return np.linalg.norm(p[springs[:,1]] - p[springs[:,0]],axis=1)
        ratio = lengths(b) / lengths(v)
        require(ratio.min() > .97 and ratio.max() < 1.03, 'Excessive spring strain')
        result[side] = dict(input_sha256=cur['sha256'], points=int(np.any(delta!=0,axis=1).sum()),
                            max_offset_BU=float(np.linalg.norm(delta,axis=1).max()),
                            min_edge_factor=float(ratio.min()), max_edge_factor=float(ratio.max()),
                            before=brief(g,o,v,adj,common,rows),
                            after=brief(g,o,b,adj,common,rows))
        deltas[side] = delta
        corrected[side] = dict(cur, v=target)
    result['symmetry'] = bilateral(base, corrected)
    name = 'web_locked' if lock_lateral else 'web'
    np.savez_compressed(HERE/(name+'.npz'),**deltas)
    (HERE/(name+'.json')).write_text(json.dumps(result, indent=2, allow_nan=False)+'\n')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('prefix', nargs='?', default='work/fine')
    parser.add_argument('--lock-lateral', action='store_true')
    opts = parser.parse_args()
    run(opts.prefix, opts.lock_lateral)
