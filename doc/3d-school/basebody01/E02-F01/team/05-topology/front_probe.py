"""Front projection diagnostics for F01's medial and lateral ankle transitions."""
import argparse
import json
from pathlib import Path

import numpy as np
from audit import HERE, load, local, unit, require


def sample_column(xyz, normals, y, z):
    # Solve y,z barycentric coordinates and sort real intersections by x.
    e, h = xyz[:, 1] - xyz[:, 0], xyz[:, 2] - xyz[:, 0]
    det = e[:, 1] * h[:, 2] - h[:, 1] * e[:, 2]
    valid = np.abs(det) > 1.e-19
    dy, dz = y - xyz[:, 0, 1], z - xyz[:, 0, 2]
    det = np.where(valid, det, 1)
    u = (dy * h[:, 2] - dz * h[:, 1]) / det
    w = (dz * e[:, 1] - dy * e[:, 2]) / det
    visible = valid & (u >= 0) & (w >= 0) & (u + w <= 1)
    count = int(visible.sum())
    if count == 0:
        return 0, [], None
    X = xyz[:, 0, 0] + e[:, 0] * u + h[:, 0] * w
    a = np.sort(X[visible])
    coords = a[np.r_[True, np.diff(a) > 1.e-10]]
    k = np.where(visible, X, -np.inf).argmax()
    n = unit(np.array([1 - u[k] - w[k], u[k], w[k]]) @ normals[k])
    return len(coords), coords.tolist(), n.tolist()


def probe(prefix):
    original = load("work/", "L")
    current = load(prefix, "L")
    f = current.get("f", original["f"])
    v = local(current["v"], "L")
    p = v[f]
    n = np.zeros_like(v)
    np.add.at(n, f, np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])[:, None, :])
    n = unit(n)
    near, far = p[:, :, 2].min(axis=1), p[:, :, 2].max(axis=1)
    counts = {}
    rays = []
    for z in np.arange(20., 36.5, .5) / 1000:
        ids = f[(near <= z) & (z < far)]
        xyz, normals = v[ids], n[ids]
        for y in np.r_[np.arange(-16., -6.75, .25), np.arange(7., 16.25, .25)] / 1000:
            count, depths, normal = sample_column(xyz, normals, y, z)
            counts[count] = counts.get(count, 0) + 1
            if z == .029 and y in (-.012, -.01125, .01125, .012):
                rays.append(dict(y_BU=y, z_BU=z, surface_intersections=count,
                                 x_BU=depths, smooth_normal=normal))
    return dict(source=current["path"], sha256=current["sha256"],
                intersection_histogram=dict(sorted(counts.items())), fixed_rays=rays)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prefixes", nargs="+", help="Relative prefixes of pairs under E02-F01")
    args = parser.parse_args()
    report = {
        "scope": "Left patch only. Distinct intersections along +X rays. Several intervals may indicate occlusion, not self-intersection.",
        "coordinates_BU": "(x,y,z)=(X,Y-.0667,Z-.018), +X viewer",
        "grid_BU": "Z=.020 to .036 every .0005 and abs(Y)=.007 to .016 every .00025",
        "normal": "Normalized linear interpolation of the area-weighted vertex normals, no material or shader.",
        "cases": {}}
    for prefix in args.prefixes:
        result = probe(prefix)
        require(sum(result["intersection_histogram"].values()) == 2442, "Incomplete sampling")
        key = Path(prefix).name
        require(key not in report["cases"], "Duplicate label")
        report["cases"][key] = result
        print(key, result["intersection_histogram"])
    (HERE / "front_probe.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
