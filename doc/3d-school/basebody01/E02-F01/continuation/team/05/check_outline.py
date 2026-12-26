"""Measure outline.npz in R1 cameras. Use local meshes and pre-existing F01 masks only."""
import hashlib
import json
import sys

import numpy as np
from scipy.spatial import cKDTree

from outline import HERE, ROOT, local, delta

# The R1 projection module uses its saved fit as a default only.
# Pass v explicitly and override E with the actual re-opened triangle edges.
sys.path.insert(0, str(ROOT / "team/01-reference"))
import project

VIEWS = {"front": 1.25, "inner": 0., "back": 2.25}


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def band_errors(errors):
    absolute = np.abs(errors)
    return dict(mean=float(absolute.mean()), p95=float(np.percentile(absolute, 95)),
                max=float(absolute.max()), left_right_mean=absolute.mean(0).tolist(),
                signed_left_right_mean=errors.mean(0).tolist())


def metrics(v, view):
    ys, err, xs, bottom_err = project.errors(view, VIEWS[view], v=1000 * v)
    assert np.isfinite(err).all() and np.isfinite(bottom_err).all()
    valid = ys >= 650
    rows = project.REF[view + "_row"][ys[valid]] + [0, 1]
    cols = project.REF[view + "_col"][xs, 1] + 1

    def points(x, bottom):
        return np.vstack([np.c_[x[:, 0], ys[valid] + .5], np.c_[x[:, 1], ys[valid] + .5],
                          np.c_[xs + .5, bottom]])

    a, b = points(rows, cols), points(rows + err[valid], cols + bottom_err)
    dist = np.linalg.norm(a[:, None, :] - b[None, :, :], axis=2)
    nearest = np.r_[dist.min(axis=0), dist.min(axis=1)]
    report = dict(rows=[int(ys[0]), int(ys[-1])], all_rows=band_errors(err),
                  lower_rows=band_errors(err[valid]), nearest_mean=float(nearest.mean()),
                  nearest_p95=float(np.percentile(nearest, 95)))
    if view != "inner":
        for lo, hi in [(720, 754), (755, 785), (786, 794)]:
            report[f"rows_{lo}_{hi}"] = band_errors(err[(ys >= lo) & (ys <= hi)])
    return report


def quad_data(v, q):
    # On each quadrilateral evaluate all four consecutive triangles,
    # i.e. the two diagonals. The total area vector gives the quad normal.
    e = np.roll(v[q], -1, axis=1) - v[q]
    h = np.roll(e, -1, axis=1)
    t = np.cross(e, h)
    double_area = np.linalg.norm(t, axis=-1)
    assert double_area.min() > 0.
    corner_n = t / double_area[:, :, None]
    n = t.sum(axis=1)
    n /= np.linalg.norm(n, axis=1)[:, None]
    assert (dot(corner_n, n[:, None]) > 0.).all()
    return corner_n, n, double_area, dot(e, e), dot(h, h), dot(e, h)


def dot(a, b):
    return np.einsum("...i,...i->...", a, b)


def angle(a, b):
    return np.degrees(np.arccos(np.clip(dot(a, b), -1., 1.)))


def shape(old, new, q):
    t0, n0, a0, ex0, ey0, c0 = quad_data(old, q)
    t, n, a, ex, ey, c = quad_data(new, q)
    turn = angle(t0, t)
    assert turn.max() < 90.
    ratio = a / a0
    tr = (ex * ey0 + ey * ex0 - 2. * c * c0) / a0**2
    stretch = np.sqrt(.5 * (tr + np.sqrt(np.maximum(tr**2 - 4. * ratio**2, 0.))))
    compression = ratio / stretch
    edge_keys = np.sort(np.c_[q.ravel(), np.roll(q, -1, axis=1).ravel()], axis=1)
    keys = edge_keys[:, 0].astype(np.int64)*len(new) + edge_keys[:, 1]
    ix = np.argsort(keys)
    touched = (old != new).any(axis=1)[q].any(axis=1)
    match = keys[ix[:-1]] == keys[ix[1:]]
    left, right = ix[:-1][match] // 4, ix[1:][match] // 4
    region = touched[left] | touched[right]
    phi0 = angle(n0[left[region]], n0[right[region]])
    phi = angle(n[left[region]], n[right[region]])
    return dict(corner_triangles=int(a.size), affected_quads=int(touched.sum()),
                reversed=int((turn >= 90.).sum()), area_min_BU2=float(a.min()/2),
                normal_change_max_deg=float(turn.max()), area_ratio=[float(ratio.min()), float(ratio.max())],
                tangent_factors=[float(compression.min()), float(stretch.max())],
                adjacent_pairs=int(region.sum()),
                adjacent_angle_R1_p99_max_deg=np.percentile(phi0, [99., 100.]).tolist(),
                adjacent_angle_trial_p99_max_deg=np.percentile(phi, [99., 100.]).tolist(),
                adjacent_angle_abs_change_p99_max_deg=np.percentile(abs(phi - phi0), [99., 100.]).tolist())


def check(side, displacement):
    src = ROOT / "work" / f"reopen{side}.npz"
    with np.load(src) as a:
        v = a["v"]
        old = local(v, side)
        assert np.array_equal(displacement, delta(v, side))
        candidate = (v.astype(np.float64) + displacement).astype(np.float32)
        new = local(candidate, side)
        x, y, z = old.T
        toes = np.unique(a["f"][a["parent"] >= 648])
        fixed = {"toe_x_ge_072": x >= .072, "nail": a["nail"].any(axis=1),
                 "ground": v[:, 2].astype(float) <= .018010001,
                 "heel_midfoot": x <= .036, "shin_ankle": z >= .022, "sole": z <= .003}
        for mask in fixed.values():
            assert not displacement[mask].any()
            assert np.array_equal(candidate[mask], v[mask])
        assert np.array_equal(v[toes], candidate[toes])
        assert np.array_equal(v[:, (0, 2)], candidate[:, (0, 2)])
        changed = np.flatnonzero((v != candidate).any(axis=1))
        heel = x < .026
        ball = (x >= .055) & (x < .075)
        supports = [int((fixed["ground"] & m).sum()) for m in
                    (heel, ball & (y < -.004), ball & (y > .006))]
        assert supports == [74, 19, 4]
        item = dict(source=str(src.relative_to(ROOT)), sha256=sha256(src),
                    point_count=len(v), displacement_nonzero=int(np.count_nonzero(displacement)),
                    moved_float32=len(changed), min_max_local_BU=[old[changed].min(0).tolist(), old[changed].max(0).tolist()],
                    max_absolute_change_BU=np.abs(new - old).max(0).tolist(),
                    fixed_vertex_counts={k: int(m.sum()) for k, m in fixed.items()},
                    toe_patch_unchanged_after_f32=len(toes), contacts_heel_medial_lateral=supports,
                    all_ground_vertices_fixed=True, x_z_unchanged=True, shape=shape(old, new, a["q"]))
        if side == "L":
            project.E = project.edge_table(a["f"])
            item["views_px"] = {label: {view: metrics(coords, view) for view in VIEWS} for label, coords in
                                (("R1", old), ("outline", new))}
            assert item["views_px"]["R1"]["inner"] == item["views_px"]["outline"]["inner"]
            for view in ("front", "back"):
                r1, trial = (item["views_px"][key][view] for key in ("R1", "outline"))
                assert trial["all_rows"]["mean"] < r1["all_rows"]["mean"] and trial["nearest_mean"] < r1["nearest_mean"]
        return item, (old, new - old, a["q"])


def canonical(q):
    # Preserve face order up to a cyclic offset and sort by vertex labels.
    order = (q.argmin(1)[:, None] + np.arange(4)) % 4
    rotated = np.take_along_axis(q, order, axis=1)
    return rotated[np.lexsort(rotated.T)]


def bilateral(left, right):
    # The two data sets have different vertex order. Match in local coordinates
    # and verify the full opposite winding to reject nearest-neighbor mistakes.
    old_l, d_l, q_l = left
    old_r, d_r, q_r = right
    dist, link = cKDTree(old_l).query(old_r)
    assert np.unique(link).size == len(old_l) == len(old_r) and dist.max() < .00008
    assert np.array_equal(canonical(q_l), canonical(link[q_r][:, ::-1]))
    err = np.linalg.norm(d_l[link] - d_r, axis=1)
    assert err.max() < 2.e-7
    return dict(vertex_bijection=len(link), opposite_winding_quads=len(q_l),
                R1_mirror_distance_max_BU=float(dist.max()),
                mirrored_shift_max_delta_BU=float(err.max()))


if __name__ == "__main__":
    trial = HERE / "outline.npz"
    report = dict(outline_sha256=sha256(trial), pixel_scale_BU=.00025, pitch_deg=VIEWS,
                  reference_png_sha256=sha256(ROOT.parent / "foot-review/F01.png"),
                  reference_mask_sha256=sha256(ROOT / "records/reference.npz"))
    with np.load(trial) as sample:
        report["L"], left = check("L", sample["L"])
        report["R"], right = check("R", sample["R"])
    report["bilateral"] = bilateral(left, right)
    (HERE / "outline.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    for side in "LR":
        print(side, report[side]["shape"])
    for label, views in report["L"]["views_px"].items():
        for view, item in views.items():
            print(label, view, *np.round([item[k]["mean"] for k in ("all_rows", "lower_rows")] +
                                         [item["nearest_mean"], item["nearest_p95"]], 5))
