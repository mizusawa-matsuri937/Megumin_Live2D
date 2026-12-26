"""Optional second pass on web.npz. Does not change the fifth toe."""
from web import HERE, local, load, patches, ease, cKDTree, np
from audit import topology, local_shape


def additional(p,g):
    x,y,z = p.T
    delta = np.zeros_like(p)
    def gaussian(cx, rx, cy, ry):
        return np.exp(-((x-cx)/rx)**2 - ((y-cy)/ry)**2)
    # Even the slope of the medial part of the hallux where the front-facing
    # component of the normal nearly vanishes. Freeze the tip and the pad.
    medial = (.104*gaussian(74.65,7.15,-15.95,2.7)
             -.260*gaussian(88.35,4.7,-16.,2.3)
             -.088*gaussian(84.23,3.99,-14.05,1.74)
             +.064*gaussian(83.2,5.5,-18.35,1.44)
             -.230*gaussian(89.65,3.85,-18.67,1.98))
    fade = ease(x,68.5,73.1)*ease(-x,-93.68,-90.3)*ease(z,4.5,10.1)*ease(-y,11.35,14.2)
    delta[:,2] = fade*medial

    # Soften the upper wall of digit three with enough clearance from four.
    digits = [np.unique(f) for f in patches(g)]
    add = ((.051+.175*ease(z,4.25,6.85))*gaussian(89.12,3.85,8.43,2.14)
           *ease(x,82.2,86.4)*ease(-x,-93.08,-89.2)*ease(z,1.8,4.0)*ease(-z,-10.5,-7.2))
    delta[digits[2],1] = add[digits[2]]
    take = (-.028*gaussian(85.8,3.1,8.52,1.99)
            *ease(x,81.15,84.2)*ease(-x,-88.3,-86.0)*ease(z,2.,4.6)*ease(-z,-10.,-7.))
    delta[digits[3],1] = take[digits[3]]
    assert not delta[digits[4]].any()
    return delta


def main():
    gs = [load('work/reopen',s) for s in 'LR']
    points = [1000*local(g['v'],s) for s,g in zip('LR',gs)]
    left = additional(points[0],gs[0])
    first = np.load(HERE/'web.npz')
    out = {}
    for g,p,s in zip(gs,points,'LR'):
        d,ix = cKDTree(points[0]).query(p)
        active = p[:,0] > 65
        assert d[active].max() < .0001 and len(np.unique(ix[active])) == active.sum()
        step = left[ix]*[.001,.001 if s=='L' else -.001,.001]
        prior = g['v']+first[s]
        target = (prior.astype(float)+step).astype('f')
        out[s] = target - g['v']
        assert np.array_equal(target,g['v']+out[s])
        protected = (g['uvw'][:,2]>0) | (g['nail']!=0).any(1) | (p[:,2]<=1.7)
        assert not out[s][protected].any()
        assert np.array_equal(target[patches(g)[4]],prior[patches(g)[4]])
        t = local(target,s)
        stats,_,adj,common,rings = topology(g['q'],len(p),local(g['v'],s),t)
        shape = local_shape(g,p*.001,t,adj,common,rings)
        print(s,stats['changes'],stats['max_shift_BU'],shape['max_hinge_deg'],shape['max_warp_deg'],
              shape['regions']['toe_webs']['hinge_deg_p99'],shape['min_area_ratio'],shape['max_area_ratio'])
    np.savez_compressed(HERE/'refine.npz', **out)


if __name__ == '__main__':
    main()
