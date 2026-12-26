"""Orthographic lower-face inspection of a build.py --save-tri readback.

python3 src/measure.py work/root/base review/measure_base.json
Both arguments resolve relative to stage1e, independent of the working directory.
Only the input pair and NumPy are required. No model generator is imported.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
PITCH = (-15, 0, 10, 15, 25, 35)
YAW = (-45, -37.5, 37.5, 45)
X, Y, Z = range(3)
EPS = 1e-7  # millimetres, used to include vertices on a section plane
SEAM, INNER = "602A28", "7B3336"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read_head(stem):
    binary, manifest = (Path(str(stem) + ext).read_bytes() for ext in (".tri", ".json"))
    index = json.loads(manifest)
    total = sum(rec["tri"] for rec in index.values())
    if len(binary) != total * 23 * 4:
        raise ValueError("The triangle file size does not match the object index")
    start = 0
    for name, rec in index.items():
        if name == "Face.Head":
            break
        start += rec["tri"]
    else:
        raise ValueError("Missing Face.Head")
    raw = np.frombuffer(binary, "<f4").reshape(-1, 23)[start:start + rec["tri"]]
    tri = raw[:, :9].astype("float64").reshape(-1, 3, 3)
    box = [tri.min((0, 1)), tri.max((0, 1))]
    if not np.isfinite(raw).all() or not np.allclose(
            box, [rec["min"], rec["max"]], rtol=0, atol=1e-5):
        raise ValueError("Face.Head bounds do not match. Check the file pair and object order")
    source = dict(stem=stem.name, triangles=total, head_triangles=len(raw),
                  tri_sha256=digest(binary), json_sha256=digest(manifest),
                  head_sha256=digest(raw.tobytes()))
    return tri, np.rint(raw[:, 18:21]).astype(int), source


def edges_of(faces):
    pairs = np.stack([faces, np.roll(faces, -1, axis=1)], axis=-1).reshape(-1, 2)
    return np.unique(np.sort(pairs, axis=1), axis=0)


def cut(points, edges, height, level):
    """Exact support candidates for a linear section, including coplanar edges."""
    d = height - level
    on = np.abs(d) <= EPS
    a, b = edges.T
    crossing = ((d[a] < -EPS) & (d[b] > EPS)) | ((d[a] > EPS) & (d[b] < -EPS))
    a, b = a[crossing], b[crossing]
    t = d[a] / (d[a] - d[b])
    return np.vstack([points[on], points[a] + t[:, None] * (points[b] - points[a])])


def rim_center(vertices, faces, colors):
    """Use the two external borders of the seam, never a tooth or the mouth cavity."""
    seam = (colors == list(bytes.fromhex(SEAM))).all(axis=1)
    other = ~(seam | (colors == list(bytes.fromhex(INNER))).all(axis=1))
    seam_edges = set(map(tuple, edges_of(faces[seam])))
    skin_edges = set(map(tuple, edges_of(faces[other])))
    rim = np.array(sorted(seam_edges & skin_edges), dtype=int)
    if not len(rim):
        raise ValueError("No shared edges between lip seam and skin. Check the seam palette")
    ids, local = np.unique(rim.ravel(), return_inverse=True)
    p = vertices[ids]
    ends = cut(p, local.reshape(-1, 2), p[:, X], 0)
    if len(ends) != 2:
        raise ValueError(f"Expected two outer lip borders at X=0, found {len(ends)}")
    return ends[np.argsort(ends[:, Z])], seam


def camera(yaw, elevation):
    y, e = map(math.radians, (yaw, elevation))
    s, c, a, b = math.sin(y), math.cos(y), math.sin(e), math.cos(e)
    # Right, up and camera direction, matching preview.cpp.
    return np.array([[c, s, 0], [-s*a, c*a, b], [s*b, -c*b, a]])


def center_hit(screen, faces, seam, colors):
    """Closest Face.Head triangle along a ray through the projected lip midpoint."""
    a, b, c = screen[faces].transpose(1, 0, 2)
    b, c = b - a, c - a
    area = b[:, 0]*c[:, 1] - b[:, 1]*c[:, 0]
    ids = np.flatnonzero(np.abs(area) > 1e-10)
    u = (a[ids, 1]*c[ids, 0] - a[ids, 0]*c[ids, 1]) / area[ids]
    v = (a[ids, 0]*b[ids, 1] - a[ids, 1]*b[ids, 0]) / area[ids]
    ok = (u >= -1e-8) & (v >= -1e-8) & (u + v <= 1 + 1e-8)
    ids = ids[ok]
    if not len(ids):
        return None
    distance = a[ids, 2] + u[ok]*b[ids, 2] + v[ok]*c[ids, 2]
    i = np.argmax(distance)
    return dict(seam=bool(seam[ids[i]]), rgb="%02X%02X%02X" % tuple(colors[ids[i]]),
                toward_camera_mm=distance[i])


def projection(mesh, center, bottom, yaw, elevation):
    vertices, edges, faces, seam, colors = mesh
    axes = camera(yaw, elevation)
    p = (vertices - center) @ axes.T
    lowest = np.argmin(p[:, 1])
    h = -p[lowest, 1]
    fixed = -(bottom - center) @ axes[1]
    if h <= 0:
        raise ValueError("Mouth is below the projected lower silhouette")
    widths = {}
    support_xyz = {}
    outline = []
    for pct in range(5, 101, 5):
        row = cut(vertices, edges, p[:, 1], h * (pct / 100 - 1))
        x = (row - center) @ axes[0]
        i, j = x.argmin(), x.argmax()
        if pct % 25 == 0:
            widths[str(pct)] = x[j] - x[i]
            support_xyz[str(pct)] = [row[i], row[j]]
        if yaw == 0:
            outline.append([pct, x[i], x[j]])
    w = widths["100"]
    result = dict(yaw=yaw, elevation=elevation, H=h, W=w, H_over_W=h/w,
                  fixed_bottom_H=fixed, fixed_bottom_H_over_W=fixed/w,
                  lowest_xyz=vertices[lowest], widths_mm=widths,
                  mouth_ray=center_hit(p, faces, seam, colors))
    if yaw == 0:
        result.update(support_xyz=support_xyz, outline=outline)
    return result


def band_tip(vertices, edges, z0, z1):
    """Forward extreme in a closed Z band, including section cuts at both limits."""
    z = vertices[:, Z]
    p = np.vstack([vertices[(z > z0) & (z < z1)],
                   cut(vertices, edges, z, z0), cut(vertices, edges, z, z1)])
    pt = p[p[:, Y].argmin()]
    return dict(xyz=pt, band_z=[z0, z1], inside_band=bool(z0 + EPS < pt[Z] < z1 - EPS))


def sagittal(vertices, faces, x, lip):
    """Intersect whole triangles with a vertical plane, preserving segments.

    Edge crossings alone do not establish both depths. For example, an edge
    on the back of the head may lie between two rings on the front.
    """
    triangles = vertices[faces]
    hit = ((triangles[:, :, X].min(axis=1) <= x + EPS)
           & (triangles[:, :, X].max(axis=1) >= x - EPS)
           & (triangles[:, :, Z].min(axis=1) <= lip + 43))
    lines, ids = [], []
    ring = np.array([[0, 1], [1, 2], [2, 0]])
    for tri in triangles[hit]:
        p = cut(tri, ring, tri[:, X], x)
        if len(p) == 2:
            ids.append([len(lines), len(lines) + 1])
        elif len(p) == 3:  # Coplanar triangle
            ids.extend(ring + len(lines))
        lines.extend(p)
    if not ids:
        return []
    points, segments = np.array(lines), np.array(ids)
    z = points[:, Z]
    top = lip + (43 if not x else 2)
    levels = sorted({*range(math.ceil(z.min()), math.ceil(top)), float(z.min())})
    if not x:
        levels = sorted(set(levels) | set(z[z <= top]))
    samples = []
    for level in levels:
        p = cut(points, segments, z, level)
        if len(p):
            samples.append([level, -p[:, Y].min(), -p[:, Y].max()])
    return samples


def profile(vertices, edges, faces, center, bottom):
    z = vertices[:, Z]
    lip = center[Z]
    zones = dict(nose=(lip + 20, lip + 48), lower_lip=(lip - 8, lip - 1),
                 chin_front=(z.min(), 1258))
    extrema = {key: band_tip(vertices, edges, *bounds) for key, bounds in zones.items()}
    points = {key: item["xyz"] for key, item in extrema.items()}
    # A support point where the front turns under the chin, independent of
    # the existence of a local anterior peak. Tie-break by testing real vertices.
    points.update(mouth=center, chin_bottom=bottom, chin_turn_45=vertices[
        np.argmin(vertices[:, Y] + z)])
    offsets = {k: [-p[Y] + center[Y], p[Z] - lip] for k, p in points.items()}
    leads = {a + "_minus_" + b: points[b][Y] - points[a][Y] for a, b in (
        ("nose", "lower_lip"), ("lower_lip", "chin_front"),
        ("lower_lip", "chin_turn_45"), ("lower_lip", "chin_bottom"),
        ("chin_front", "chin_bottom"))}
    curve = []
    levels = sorted({*range(math.ceil(z.min()), math.ceil(lip + 43)),
                     1241, 1258, *[float(k[Z]) for k in points.values()]})
    for level in levels:
        row = cut(vertices, edges, z, level)
        f = row[np.argmin(row[:, Y])]
        r = row[np.argmax(row[:, Y])]
        curve.append([level, -f[Y], -r[Y], row[:, X].min(), row[:, X].max(), f[X], r[X]])
    bands = {row[0]: row[1] for row in curve}
    sections = {str(x): sagittal(vertices, faces, x, lip) for x in (0, 10, 20, 30, 40, 50)}
    mids = {row[0]: row[1] for row in sections["0"]}
    return dict(xyz=points, extrema=extrema, relative_to_mouth_FZ=offsets,
                forward_differences_mm=leads, front_1241_mm=bands[1241],
                front_1258_mm=bands[1258], front_1258_minus_1241_mm=bands[1258]-bands[1241],
                midline_1258_minus_1241_mm=mids[1258]-mids[1241],
                silhouette=curve, sagittal_by_x=sections)


def canonical(value):
    if isinstance(value, dict):
        return {k: canonical(v) for k, v in value.items()}
    if isinstance(value, (tuple, list, np.ndarray)):
        return [canonical(v) for v in value]
    if isinstance(value, (float, np.floating)):
        return round(float(value), 6) or 0.0
    return value


def measure(stem):
    tri, colors, source = read_head(stem)
    vertices, inv = np.unique(tri.reshape(-1, 3), axis=0, return_inverse=True)
    faces = inv.reshape(-1, 3)
    edges = edges_of(faces)
    bounds, seam = rim_center(vertices, faces, colors)
    center = bounds.mean(axis=0)
    bottom = vertices[vertices[:, Z].argmin()]
    mesh = (vertices, edges, faces, seam, colors)
    views = [projection(mesh, center, bottom, 0, pitch) for pitch in PITCH]
    oblique = [projection(mesh, center, bottom, yaw, pitch) for yaw in YAW for pitch in PITCH]
    return canonical(dict(source=source, method={
        "units": "Orthographic. World mm. +Z up, -Y forward (F). Positive elevation looks down. Positive yaw looks from +X.",
        "scope": "Only Face.Head. No ears, separate eye pieces, hair, clothing, neck, line art, texture or perspective.",
        "mouth": "Midpoint of the two X=0 outer edges between #602A28 seam and skin. Inner #7B3336 wall excluded. Fixed point in all views.",
        "mouth_ray": "First Face.Head hit at the projected lip midpoint. Positive depth is closer to camera. Single-ray sample only.",
        "H": "Projected distance down from lip midpoint to lowest head silhouette. This may move under the jaw. fixed_bottom_H tracks the original world-lowest vertex.",
        "W": "Screen span of all triangle intersections at the projected lip height. Oblique spans include the far cheek and rear contour. H/W is comparable to frontal references only at yaw=elevation=0.",
        "widths_mm": "Projected widths at 25, 50, 75 and 100 percent of H upward from the projected bottom. support_xyz contains the two world endpoints.",
        "outline": "[percent H, left, right] in screen mm relative to mouth X. Samples every 5 percent, frontal views only.",
        "profile": "F = -Y. Each band extreme is maximum F, not an anatomical label. inside_band=false means no separate peak was established. chin_turn_45 maximizes F-Z, chin_bottom minimizes Z.",
        "silhouette": "[Z, front F, rear F, left X, right X, front X, rear X] from world-Z plane intersections. Includes jaw underside. Rear becomes skull at greater heights.",
        "sagittal_by_x": "Vertical triangle sections at fixed world X. [Z, front F, rear F] every 1 mm, plus lowest point and midline breakpoints. X=0 can enter the oral opening. For the side silhouette, use silhouette."
    }, seam_outer_xyz=bounds, front=views, oblique=oblique,
        profile=profile(vertices, edges, faces, center, bottom)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="paired .tri/.json stem, relative to stage1e")
    parser.add_argument("output", help="measurement .json, relative to stage1e")
    args = parser.parse_args()
    stem, dest = ((ROOT / arg).resolve() for arg in (args.input, args.output))
    if stem.suffix in (".tri", ".json"):
        stem = stem.with_suffix("")
    if dest.suffix != ".json" or dest == Path(str(stem) + ".json").resolve():
        parser.error("Specify a separate .json report path")
    report = measure(stem)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(report, indent=1, ensure_ascii=False, allow_nan=False) + "\n")
    print("elevation       H       W     H/W     W25     W50     W75")
    for row in report["front"]:
        print(f'{row["elevation"]:9} {row["H"]:7.3f} {row["W"]:7.3f} {row["H_over_W"]:7.4f}',
              *(f"{v:7.3f}" for v in list(row["widths_mm"].values())[:3]))
    print("F(1258) - F(1241) in mm:", report["profile"]["front_1258_minus_1241_mm"])


if __name__ == "__main__":
    main()
