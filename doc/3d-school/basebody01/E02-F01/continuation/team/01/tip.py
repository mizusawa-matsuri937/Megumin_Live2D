"""Optional fifth-digit lateral rounding. Input and additive outputs are world BU."""
from pathlib import Path
import hashlib
import json
import sys
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / 'team/05-topology'))
from audit import load, local, topology, quad_data, angle


def ramp(x, lo, hi):
    t = np.clip((x-lo)/(hi-lo), 0., 1.)
    return t*t*(3.-2.*t)


def plate_halo(g):
    """Enclose all shader-active triangles for either diagonal, then lock one extra quad ring."""
    q = g['q']
    uv = g['uvw'][q].astype('f8')
    nearest = np.maximum(np.maximum(uv.min(1), -uv.max(1)), 0.)[:, :2]
    maybe = ((nearest**2.71).sum(1) <= 1.16**2.71) & (uv[:, :, 2].max(1) > 0)
    locked = np.zeros(len(g['v']), bool)
    locked[q[maybe]] = True
    locked[q[locked[q].any(1)]] = True
    return locked


def build(side, web):
    g = load('work/reopen', side)
    base = (g['v'].astype(float)+web).astype('f')
    p = local(base, side)
    x, y, z = (p*1000.).T
    # A smooth compression of the outermost strip. Positive local Y points
    # away from the fourth digit on both sides. No change to height or length.
    near = np.maximum(y-20.55, 0.)
    outer = near - .44*np.tanh(near/.44)
    lift = 1.-np.clip((3.74-z)/(3.74-1.70), 0., 1.)**2.35
    weight = ramp(x, 72., 78.)*ramp(x, 85.4, 83.45)*lift*ramp(z, 8., 4.85)
    dy = .61*outer*weight
    # The shader is zero outside a 1.086 radius. A nonzero gate alone
    # does not imply visible polish. Also protect the legacy rim above .001.
    halo = plate_halo(g)
    fifth = np.zeros(len(p), bool)
    digit = (g['parent']-648)//92
    fifth[g['f'][digit == 4]] = True
    lock = (~fifth | (z <= 1.7) | (y <= 20.55) | (x <= 72.) | halo |
            (g['nail'].max(1) >= .001))
    dy[lock] = 0.
    out = base.copy()
    out[:, 1] = base[:, 1].astype(float)+dy*(-.001 if side == 'L' else .001)
    delta = out-base
    changed = (delta != 0).any(1)
    assert not changed[lock].any() and not delta[:, [0, 2]].any()
    assert changed.any() and np.max(abs(delta)) < .00033
    assert np.array_equal((g['v'].astype(float)+web+delta).astype('f'), out)
    assert not changed[g['f'][digit < 4]].any()
    q, cur = g['q'], local(out, side)
    _, _, adj, _, _ = topology(q, len(p), p, cur)
    tri0, n0, a0, _ = quad_data(p, q)
    tri1, n1, a1, _ = quad_data(cur, q)
    active = changed[q].any(1)
    near_edge = adj[active[adj].any(1)]
    ratio = (a1/a0)[active]
    turn = angle(tri0, tri1)[active]
    def peak(n, tri):
        return dict(hinge_deg=float(angle(n[near_edge[:, 0]], n[near_edge[:, 1]]).max()),
                    warp_deg=float(angle(tri[:, :2], tri[:, 2:])[active].max()))
    before, after = peak(n0, tri0), peak(n1, tri1)
    assert ratio.min()>.90 and turn.max()<17.
    assert after['hinge_deg']<24. and after['warp_deg']<7.
    # A bounding-plane separation is sufficient for the added displacement:
    # every face incident on a changed point is well outside the 4-5 gap.
    faces = g['f'][changed[g['f']].any(1)]
    fourth = g['f'][digit == 3]
    separation = float(cur[faces, 1].min()-cur[fourth, 1].max())
    assert separation > .003
    uv = g['uvw'][changed].astype(float)
    rad = (np.abs(uv[:, :2])**2.71).sum(1)**(1./2.71)
    assert rad.min() > 1.5
    info = dict(r1=g['sha256'], changed=int(changed.sum()),
                max_delta_BU=float(abs(delta).max()), min_local_xyz_BU=p[changed].min(0).tolist(),
                max_local_xyz_BU=p[changed].max(0).tolist(), changed_plate_halo=int(changed[halo].sum()),
                min_changed_radius=float(rad.min()), max_old_rim=float(g['nail'][changed].max()),
                changed_positive_gate=int((uv[:, 2]>0).sum()), min_4th_to_changed_face_separation_BU=separation,
                max_face_rotation_deg=float(turn.max()), area_ratio=[float(ratio.min()), float(ratio.max())],
                affected_quads=int(active.sum()), local_before=before, local_after=after,
                sha256_delta=hashlib.sha256(delta).hexdigest())
    return delta, info


if __name__ == '__main__':
    web_file = HERE.parent/'03/web.npz'
    info = dict(web_sha256=hashlib.sha256(web_file.read_bytes()).hexdigest())
    patches = {}
    with np.load(web_file) as web:
        for side in 'LR':
            patches[side], info[side] = build(side, web[side])
            print(side, info[side])
    np.savez_compressed(HERE/'tip.npz', **patches)
    with np.load(HERE/'tip.npz') as check:
        assert all(np.array_equal(check[s], patches[s]) for s in 'LR')
    (HERE/'tip.json').write_text(json.dumps(info, indent=2, allow_nan=False)+'\n')
