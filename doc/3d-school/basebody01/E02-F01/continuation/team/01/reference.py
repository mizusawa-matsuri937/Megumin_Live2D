"""Quantify which visible surface points cause the front/back discrepancy, without moving cameras."""
import json
import re
import sys
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
R2 = HERE.parents[1]
R1 = R2.parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(R1/'team/01-reference'))
import project
from audit import input_audit, digest
from delivery import camera_config

ANGLES = camera_config()
WINDOW = {'front': (776, 793), 'back': (764, 781)}


def signed(row, value, side):
    """Positive means outside F01, negative means inside. Both sides use pixel edges."""
    return (value-row[side]-side)*(2*side-1)


def at_rows(v, view, rows):
    """Back-project the two 2D extremes to their actual 3D source points."""
    opposite = 'front' if view == 'back' else 'back'
    u, h = project.projection(view, ANGLES[view], v=v)
    u2, h2 = project.projection(opposite, ANGLES[opposite], v=v)
    e = project.E
    lo, hi = h[e].min(1), h[e].max(1)
    result = {}
    for row in rows:
        a, b = e[(lo <= row+.5) & (hi > row+.5)].T
        t = (row+.5-h[a])/(h[b]-h[a])
        x = u[a]+t*(u[b]-u[a])
        ref = project.REF[view+'_row'][row]
        by_side = {}
        for side, k in enumerate([x.argmin(), x.argmax()]):
            i, j = a[k], b[k]
            def blend(f):
                return f[i]+t[k]*(f[j]-f[i])
            y2 = blend(h2)
            ref2 = project.REF[opposite+'_row'][int(y2)]
            label = 'lateral' if side == (view == 'front') else 'medial'
            by_side[label] = dict(
                xyz_local_BU=(.001*blend(v)).round(8).tolist(),
                outside_px=round(float(signed(ref, x[k], side)), 4),
                opposite_y_px=round(float(y2), 4),
                same_point_outside_opposite_px=round(float(signed(ref2, blend(u2), 1-side)), 4))
        result[row] = by_side
    return result


def inspect(v, view, pitch):
    rows = np.arange(720, 795)
    u, h = project.projection(view, pitch, v=v)
    edge = project.crossings(h, u, rows+.5)
    ref = project.REF[view+'_row'][rows]+[0, 1]
    assert np.isfinite(edge).all()
    err = np.abs(edge-ref)
    width = np.diff(edge).ravel()
    def window(a, b, side=slice(None)):
        return round(float(err[(rows>=a) & (rows<=b), side].mean()), 4)
    i = int(view == 'front')
    return dict(pitch_deg=pitch, peak_width_px=round(float(width.max()), 4),
                peak_width_row=int(rows[width.argmax()]), upper_720_754_mae_px=window(720, 754),
                upper_lateral_mae_px=window(720, 754, i), upper_medial_mae_px=window(720, 754, 1-i),
                lateral_765_775_mae_px=window(765, 775, i),
                tip_lateral_mae_px=window(*WINDOW[view], i),
                forefoot_720_785_mae_px=window(720, 785),
                forefoot_720_785_width_mae_px=round(float(abs(np.diff((edge-ref)[:66])).mean()), 4))


def evaluate(path, base, tip=None):
    with np.load(path, allow_pickle=False) as data:
        assert np.array_equal(data['ids'], base['ids']) and np.array_equal(data['q'], base['q'])
        project.E = project.edge_table(data['f'])
        world = data['v']
        if tip is not None:
            world = (world.astype(float)+tip).astype('f')
        v = world.astype(float)*1000.-[0., 66.7, 18.]
    per_view = {}
    for name in WINDOW:
        t = ANGLES[name]
        per_view[name] = dict(fixed=inspect(v, name, t),
                              sensitivity_only=[inspect(v, name, pitch) for pitch in (0., t-.25, t+.25)])
    if path == R1/'work/reopenL.npz':
        per_view['back']['landmarks'] = at_rows(v, 'back', [720, 735, 750, 760, 770, 775, 780, 784, 786, 788, 790])
    return dict(mesh=str(path.relative_to(R1)), sha256=digest(path),
                additive_tip=tip is not None, **per_view)


if __name__ == '__main__':
    rgb = input_audit()
    path = R1/'work/reopenL.npz'
    base = dict(np.load(path))
    results = {'R1': evaluate(path, base)}
    web = R2/'work/webL.npz'
    with np.load(HERE.parent/'03/web.npz') as delta, np.load(web) as data:
        assert np.array_equal(base['v']+delta['L'], data['v'])
    results['web'] = evaluate(web, base)
    with np.load(HERE/'tip.npz') as patch:
        results['web_with_tip'] = evaluate(web, base, patch['L'])
    for name in sys.argv[1:]:
        if not re.fullmatch('[a-zA-Z0-9_-]+', name):
            raise ValueError('Expected a local candidate label')
        results[name] = evaluate(R2/'work'/(name+'L.npz'), base)
    report = dict(reference_sha256=rgb['approved_sha256'], reference_crops=rgb['views'],
                  local_origin_BU=[0., .0667, .018], pitch_deg=ANGLES,
                  anchor_uv_sign_X_milliBU=project.VIEW, pixel_scale_BU=.00025,
                  tip_rows_inclusive=WINDOW, tip_sha256=digest(HERE/'tip.npz'), cases=results)
    (HERE/'reference.json').write_text(json.dumps(report, indent=2, allow_nan=False)+'\n')
    for name, data in results.items():
        for k in WINDOW:
            print(name, k, data[k]['fixed'])
