"""R1 foot slice to paired additive corrections. Distances in fit() are 1/1000 BU."""
from pathlib import Path
import json
import sys
import numpy as np
from scipy.spatial import cKDTree

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT/'team/05-topology'))
from audit import local, load, topology, local_shape, quad_data, angle
from web_relax import solve


def ease(x, lo, hi):
    t = np.clip((x-lo)/(hi-lo), 0., 1.)
    return t*t*(3-2*t)


def patches(g):
    p = g['parent']
    return [g['f'][(p >= j) & (p < j + 92)] for j in range(648,1108,92)]


def fit(g, p):
    """Adjust only the facing walls, preserving each web's shared root."""
    x, y, z = p.T
    q = g['q']
    _, edges, adj, common, _ = topology(q,len(p),p*.001,p*.001)
    ids = [np.unique(f) for f in patches(g)]
    delta = np.zeros_like(p)
    protected = (z <= 1.7) | (g['uvw'][:,2] > 0) | (g['nail'] != 0).any(1)
    def radial(cx,rx,cy,ry):
        return np.exp(-((x-cx)/rx)**2-((y-cy)/ry)**2)

    # Extend the big toe's crown through the local hollow. The falloff is
    # asymmetric because the slope steepens toward the second toe.
    crown = (.305*radial(85.2,3.05,-10.60,2.12)
             + .117*radial(83.8,4.05,-13.75,2.74)
             - .076*radial(89.1,2.72,-13.61,3.24))
    delta[:,2] = (crown*ease(x,73,78)*ease(-x,-93.4,-89.8)*ease(z,9.2,13.5)
                  *ease(-y,7.3,9.65)*ease(y,-19.2,-16.4))
    # Positive transverse movement on the third toe and the two opposite
    # movements on the fourth toe taper out before the last shared ring.
    for j, step, cx, rx, cy, ry, a, b, c, d in [
        (2,  .232, 85.52, 3.76,  8.52, 2.33, 81.1, 83.8, 89.4, 93.0),
        (3, -.165, 84.42, 3.02,  8.52, 2.08, 81.1, 83.8, 85.8, 88.3),
        (3,  .304, 82.87, 4.84, 15.34, 2.19, 77.4, 80.1, 85.5, 88.3),
        (4, -.074, 79.16, 1.82, 15.27, 1.87, 77.4, 78.9, 79.6, 81.45),
    ]:
        m = ids[j]
        gate = ease(x,a,b)*ease(-x,-d,-c)*ease(z,1.7,4.2)*ease(-z,-11.4,-7.5)
        delta[m,1] += (step*gate*radial(cx,rx,cy,ry))[m]
    delta[protected] = 0
    # Fair only areas close to stressed hinges, bounding the displacement.
    v = p+delta
    t,n,_,_ = quad_data(v,q)
    hinge = angle(n[adj[:,0]],n[adj[:,1]])
    warp = angle(t[:,:2],t[:,2:]).max(1)
    hot = (warp>16.0)
    hot[adj[hinge>26.5].ravel()] = True
    free = np.zeros(len(p),bool)
    free[q[hot].ravel()] = True
    free[q[free[q].any(1)].ravel()] = True
    free &= ~protected & (x > 73) & ((y < -6.2)|(y > 5.)) & (y<19.6)
    springs = np.vstack((edges,q[:,[0,2]],q[:,[1,3]]))
    out, info = solve(v,free,springs,q,adj,maxiter=520,cap=.036,hinge=24.9,warp=13.5,
                      weight=8.,weight_warp=10.,fidelity_edge=4.,fidelity=.25)
    print('solver',free.sum(),info)
    return out-p


def main():
    gs = [load('work/reopen',s) for s in 'LR']
    points = [1000*local(g['v'],s) for g,s in zip(gs,'LR')]
    left = fit(gs[0],points[0])
    results = {}
    for g,p,s in zip(gs,points,'LR'):
        d, ix = cKDTree(points[0]).query(p)
        active = p[:,0]>65
        assert d[active].max()<.0001 and len(np.unique(ix[active])) == active.sum()
        delta = left[ix] * [.001,.001 if s=='L' else -.001,.001]
        target = (g['v'].astype(float)+delta).astype('f')
        t = local(target,s)
        results[s] = target - g['v']
        assert not results[s][(g['uvw'][:,2]>0) | (g['nail']!=0).any(1) | (p[:,2]<=1.7)].any()
        stats,_,adj,common,rings = topology(g['q'],len(p),local(g['v'],s),t)
        shape = local_shape(g,p*.001,t,adj,common,rings)
        print(s,stats['changes'],stats['max_shift_BU'],shape['max_hinge_deg'],shape['max_warp_deg'],
              shape['regions']['toe_webs']['hinge_deg_p99'],shape['min_area_ratio'],shape['max_area_ratio'])
    np.savez_compressed(HERE/'web.npz', **results)

if __name__ == '__main__':
    main()
