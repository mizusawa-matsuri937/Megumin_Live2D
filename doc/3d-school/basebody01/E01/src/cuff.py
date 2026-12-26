"""Re-slice the A03 wrists and isolate a watertight, open-through left cuff.

Run in a normal NumPy environment after the Blender export from extract.py.
No Blender or A03 write access is needed. Units are always world BU.
"""
from __future__ import annotations

import argparse
import ctypes as C
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import numpy as np

E = Path(__file__).resolve().parents[1]
WORK, OUT = E / 'work', E / 'research/wrist'
A02 = E.parents[1] / 'assembly02/research/collision'
CUT = 0.01518692166981485  # z along the proximal forearm, or -d
SECTIONS = [.033, .034, .035, .036, .037]
TAU = 2 * np.pi


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def save_json(name, data):
    (OUT / name).write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + '\n')


def transform(vertices, mat):
    return vertices @ mat[:3, :3].T + mat[:3, 3]


def frame(hand, side):
    """Remove Blender's tiny scale anisotropy while keeping handedness and +Z."""
    mat = hand[side].astype('f8')
    rotation = mat[:3, :3] / np.linalg.norm(mat[:3, :3], axis=0)
    rotation[:, 0] -= rotation[:, 2] * (rotation[:, 0] @ rotation[:, 2])
    rotation[:, 0] /= np.linalg.norm(rotation[:, 0])
    rotation[:, 1] = np.cross(rotation[:, 2], rotation[:, 0]) * np.sign(np.linalg.det(mat[:3, :3]))
    origin = mat[:3, 3] + mat[:3, 2] * float(hand['H'][:, 2].max())
    return origin, rotation


def subset(v, f, marker):
    """Retain every triangle touched by a marked vertex, also across boundaries."""
    keep = marker[f].any(axis=1)
    indices, new_faces = np.unique(f[keep], return_inverse=True)
    return v[indices], new_faces.reshape(-1, 3), keep


def cut_cuff(v, f, materials, origin, axes):
    # All points inside the left sleeve fall inside the cylinder below. Check both
    # the material range and absence of unexpected open edges after clipping.
    loc = (v - origin) @ axes
    near = (np.linalg.norm(loc[:, :2], axis=1) < .072) & (loc[:, 2] > -.08) & (loc[:, 2] <= CUT)
    keep = np.flatnonzero(near[f].any(axis=1))
    v, f = np.unique(v[f[keep]].reshape(-1, 3), axis=0, return_inverse=True)
    v, f = v.astype('f8'), f.reshape(-1, 3)
    assert set(materials[keep].tolist()) == {3, 4, 34}
    # The source splits vertices along UV boundaries. Only exact coincidences are
    # welded. Zero-length legacy edges are diagnostics, not construction edges.
    collapsed = (f == np.roll(f, 1, axis=1)).any(axis=1)
    removed = keep[collapsed].tolist()
    f, keep = f[~collapsed], keep[~collapsed]
    z = (v - origin) @ axes[:, 2]
    cond = z[f] <= CUT
    inside = cond.all(axis=1)
    newv, newf, sources, edgeidx = [], [], [], {}
    rings = {3: [], 4: []}

    def crossing(i, j):
        key = (min(i, j), max(i, j))
        if key not in edgeidx:
            edgeidx[key] = len(v) + len(newv)
            newv.append(v[i] + (v[j] - v[i]) * ((CUT - z[i]) / (z[j] - z[i])))
        return edgeidx[key]

    for tri, allowed, fi in zip(f[~inside], cond[~inside], keep[~inside]):
        polygon, cap = [], []
        for k in range(3):
            if allowed[k] != allowed[k - 1]:
                new = crossing(tri[k - 1], tri[k])
                polygon.append(new)
                cap.append(new)
            if allowed[k]:
                polygon.append(tri[k])
        assert len(cap) == 2 and len(polygon) in (3, 4)
        rings[materials[fi]].extend(cap)
        for k in range(1, len(polygon) - 1):
            newf.append((polygon[0], polygon[k], polygon[k + 1]))
            sources.append(fi)
    v = np.vstack((v, newv))
    f = np.vstack((f[inside], newf))
    src = np.concatenate((keep[inside], sources))
    cap_start = len(f)
    m = materials[src]

    # The two boundary loops are star-shaped in this plane, around this point.
    # Sample intermediate rings and join unequal vertex counts without merging
    # corners or flattening either of the original lips.
    center = np.array([-.010, .004])
    xy = ((v - origin) @ axes[:, :2]) - center
    polar = np.mod(np.arctan2(xy[:, 1], xy[:, 0]), TAU)
    radial = np.linalg.norm(xy, axis=1)
    n = 448
    angles = TAU * np.arange(n) / n
    stacks = {}
    profiles = {}
    for mi, boundary in rings.items():
        ids, count = np.unique(boundary, return_counts=True)
        assert (count == 2).all()
        ids = ids[np.argsort(polar[ids])]
        phi = polar[ids]
        index = np.searchsorted(phi, angles)
        p, q = ids[index - 1], ids[index % len(ids)]
        left, right = np.sin(angles - polar[p]), np.sin(polar[q] - angles)
        profiles[mi] = radial[p] * radial[q] * np.sin(polar[q] - polar[p]) / (
            radial[p] * left + radial[q] * right)
        stacks[mi] = (ids, phi)
    thickness = profiles[3] - profiles[4]
    assert thickness.min() > .002
    capfaces, capmat = [], []
    cutpos = len(v)
    r0 = stacks[3]
    flat = []
    for t in np.arange(1, 19) / 18:
        if t < 1:
            radius = profiles[3] - t * thickness
            coords = radius[:, None] * np.stack([np.cos(angles), np.sin(angles)], axis=1) + center
            flat.append(origin + CUT * axes[:, 2] + coords @ axes[:, :2].T)
            r1 = np.arange(cutpos, cutpos + n), angles
            cutpos += n
        else:
            r1 = stacks[4]
        (outer, a), (inner, b) = r0, r1
        na, nb = len(a), len(b)
        i = j = -1
        ma = np.r_[.5 * (a[-1] - TAU + a[0]), .5 * (a[1:] + a[:-1]), np.inf]
        mb = np.r_[.5 * (b[-1] - TAU + b[0]), .5 * (b[1:] + b[:-1]), np.inf]
        # +X,+Y,+Z of the left wrist are reflected. Surface triangles face
        # toward +Z in world space when wound clockwise in our chart.
        while i < na - 1 or j < nb - 1:
            if ma[i + 1] < mb[j + 1]:
                capfaces.append((outer[i], inner[j], outer[i + 1]))
                i += 1
            else:
                capfaces.append((outer[i], inner[j], inner[j + 1]))
                j += 1
            capmat.append(3 if t <= .55 else 4)
        r0 = r1
    v = np.vstack([v, *flat])
    f = np.vstack([f, capfaces])
    src = np.concatenate([src, np.full(len(capfaces), -1)]).astype('i4')
    m = np.concatenate([m, capmat]).astype('i4')
    ids, idx = np.unique(f, return_inverse=True)
    v, f = v[ids].astype('f4'), idx.reshape(-1, 3).astype('i4')
    vc = v[f[cap_start:]].astype('f8')
    assert (np.cross(vc[:, 1] - vc[:, 0], vc[:, 2] - vc[:, 0]) @ axes[:, 2] > 0).all()
    # Original material slots 3,4,34 denote shell, lining, and their seam.
    # A second A03 export can supply all original mixed corner weights; if
    # unavailable, the boundary values on both pure sides determine a smooth
    # harmonic blend on the 1296 mixed faces.
    mix = np.repeat((m == 4)[:, None], 3, axis=1).astype('f4')
    if (WORK / 'dye.npy').exists():
        mix[m == 34] = np.load(WORK / 'dye.npy')
        method = 'source corner weights'
        np.save(OUT / 'dye.npy', mix[m == 34])
    elif (OUT / 'dye.npy').exists():
        mix[m == 34] = np.load(OUT / 'dye.npy')
        method = 'source corner weights'
    else:
        zone = np.full(len(v), .5, dtype='f8')
        for mi in [3, 4]:
            zone[f[:cap_start][m[:cap_start] == mi]] = mi - 3
        seam = f[m == 34]
        i = seam.ravel()
        j = np.roll(seam, -1, axis=1).ravel()
        free = (zone == .5) & (np.bincount(i, minlength=len(v)) > 0)
        for _ in range(80):
            z = np.bincount(i, weights=zone[j], minlength=len(v))
            zone[free] = z[free] / np.bincount(i, minlength=len(v))[free]
        mix[m == 34] = zone[seam]
        method = 'harmonic on seam only'
    audit = dict(plane_d_BU=-CUT, plane_origin=(origin + CUT * axes[:, 2]).tolist(),
                 plane_axis=axes[:, 2].tolist(), source_zero_area_face_ids=removed,
                 original_faces_retained_or_trimmed=len(keep), inherited_after_clip=cap_start,
                 material_counts={str(k): int(np.sum(m == k)) for k in np.unique(m)},
                 cut_rings={str(k): len(r[0]) for k, r in stacks.items()},
                 radial_thickness_range_BU=[float(thickness.min()), float(thickness.max())],
                 rim_triangles=len(capfaces), mixed_weight_source=method)
    return dict(V=v, F=f, I=m, blend=mix, cap_start=cap_start, source_face=src), audit


def check_cuff(v, f):
    edges = np.stack((f, np.roll(f, -1, axis=1)), axis=-1).reshape(-1, 2)
    keys = edges[:, 0].astype('i8') * len(v) + edges[:, 1]
    reverse = edges[:, 1].astype('i8') * len(v) + edges[:, 0]
    assert np.unique(keys).size == len(keys) and np.array_equal(np.sort(keys), np.sort(reverse))
    components = np.arange(len(v))
    while True:
        old = components.copy()
        np.minimum.at(components, edges[:, 0], components[edges[:, 1]])
        components = components[components]
        if np.array_equal(components, old):
            break
    assert (components == 0).all()
    tri = v[f].astype('f8')
    a = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    vol = np.einsum('ij,ij->', tri[:, 0], a) / 6
    area = np.linalg.norm(a, axis=1) * .5
    chi = len(v) - len(edges) // 2 + len(f)
    assert chi == 0 and area.min() > 1e-14 and vol > 0
    return dict(vertices=len(v), triangles=len(f), euler=chi, components=1, boundary_edges=0,
                nonmanifold_edges=0, winding_conflicts=0, signed_volume_BU3=vol,
                min_area_BU2=area.min(), open_through=True)


class Distance:
    """Read-only use of the paired triangle-distance BVH in assembly02."""
    def __init__(self):
        with tempfile.TemporaryDirectory(dir=OUT) as tmp:
            lib = Path(tmp) / 'local.dylib'
            subprocess.run(['clang++', '-std=c++17', '-O3', '-dynamiclib', str(A02 / 'tri.cpp'),
                            '-o', str(lib)], check=True)
            self.lib = C.CDLL(str(lib))
        i, p = C.c_int, C.c_void_p
        for sym, sig, ret in [('newbvh', [p, i, p, i], p), ('freebvh', [p], None),
                              ('checkbvh', [p, p, i, p, i, p], None)]:
            func = getattr(self.lib, sym)
            func.argtypes, func.restype = sig, ret

    def mesh(self, v, f):
        v = np.ascontiguousarray(v, 'f8')
        f = np.ascontiguousarray(f, 'i4')
        return self.lib.newbvh(v.ctypes.data, len(v), f.ctypes.data, len(f))

    def intersections(self, v0, f0, v1, f1, limit=100000):
        a, b = self.mesh(v0, f0), self.mesh(v1, f1)
        out = np.zeros(18, 'f8')
        pairs = np.empty((limit, 6), 'f8')
        try:
            self.lib.checkbvh(a, b, 2, out.ctypes.data, limit, pairs.ctypes.data)
        finally:
            self.lib.freebvh(b)
            self.lib.freebvh(a)
        assert out[0] <= limit
        return pairs[:int(out[0])]

    def measure(self, v0, f0, v1=None, f1=None):
        a = self.mesh(v0, f0)
        self_check = v1 is None
        b = a if self_check else self.mesh(v1, f1)
        out = np.zeros(18, 'f8')
        try:
            self.lib.checkbvh(a, b, 7 if self_check else 0, out.ctypes.data, 0, None)
        finally:
            if not self_check:
                self.lib.freebvh(b)
            self.lib.freebvh(a)
        report = dict(contacts=int(out[0]), cross=int(out[1]), triangles_tested=int(out[2]))
        if not self_check and out[4] >= 0:
            report.update(distance_BU=float(out[3]), face_ids=out[4:6].astype(int).tolist(),
                          point_cuff=out[6:9].tolist(), point_other=out[9:12].tolist())
        if out[0]:
            report.update(contact_bbox=out[12:18].reshape(2, 3).tolist())
        return report


def make_cuff(hand, shell, engine):
    origin, axes = frame(hand, 'L')
    data, audit = cut_cuff(shell['V'], shell['F'], shell['I'], origin, axes)
    v, f = data['V'], data['F']
    audit.update(check_cuff(v, f))
    audit['self_check'] = engine.measure(v, f)
    print(audit, flush=True)
    assert audit['self_check']['contacts'] == 0
    dest = OUT / 'cuff.npz'
    np.savez_compressed(dest, **data)
    audit['sha256'] = digest(dest)
    save_json('cuff.json', audit)
    return data


def slice_segments(v, f, z):
    """All segments of an ordinary (nontangent) z=constant plane cut."""
    side = v[:, 2] <= z
    hit = side[f]
    take = hit.any(axis=1) & ~hit.all(axis=1)
    q = f[take]
    inside = hit[take]
    def point(local):
        i, j = np.nonzero(local)
        a, b = v[q[i, j]], v[q[i, (j + 1) % 3]]
        return a[:, :2] + (b[:, :2] - a[:, :2]) * ((z - a[:, 2]) / (b[:, 2] - a[:, 2]))[:, None]
    outward = point(inside & ~np.roll(inside, -1, axis=1))
    inward = point(~inside & np.roll(inside, -1, axis=1))
    return np.stack((outward, inward), axis=1), take


def contours(seg, tol=1e-8):
    """Recover real section topology. Degree !=2 remains a hard failure."""
    pts, idx, remap = np.unique(np.rint(seg.reshape(-1, 2) / tol).astype('i8'), axis=0,
                                return_index=True, return_inverse=True)
    xy = seg.reshape(-1, 2)[idx]
    order = remap.reshape(-1, 2)
    order = order[order[:, 0] != order[:, 1]]
    adj = {}
    for a, b in order.tolist():
        adj.setdefault(a, []).append(b)
        adj.setdefault(b, []).append(a)
    bad = [k for k, n in adj.items() if len(n) != 2]
    if bad:
        raise RuntimeError(f'Section has {len(bad)} ambiguous points. Example {xy[bad[0]]}')
    loops = []
    while adj:
        k = next(iter(adj))
        route = [k]
        cursor = adj.pop(k)[0]
        while cursor != k:
            a, b = adj.pop(cursor)
            route.append(cursor)
            cursor = b if a == route[-2] else a
        loops.append(xy[route])
    return sorted(loops, key=lambda p: np.linalg.norm(p, axis=1).max())


def enclosed(loop, xy):
    x, y = (loop - xy).T
    x2, y2 = np.roll(x, -1), np.roll(y, -1)
    mask = (y > 0) != (y2 > 0)
    return bool(np.count_nonzero(x[mask] > y[mask] * ((x2[mask] - x[mask]) /
                                                       (y2[mask] - y[mask]))) % 2)


def nearest(points, seg):
    """Return point, its projection, distance using the actual finite segments."""
    points = points.reshape(-1, 2)
    x, y = seg[:, 0].T
    dx, dy = (seg[:, 1] - seg[:, 0]).T
    inv = 1 / np.maximum(dx ** 2 + dy ** 2, 1e-32)
    best = float('inf')
    for i in range(0, len(points), 96):
        q = points[i:i + 96]
        u, w = q[:, 0, None] - x, q[:, 1, None] - y
        t = np.clip((u * dx + w * dy) * inv, 0, 1)
        d2 = (u - t * dx)**2 + (w - t * dy)**2
        a, b = np.unravel_index(d2.argmin(), d2.shape)
        if d2[a, b] < best:
            best = d2[a, b]
            pair = q[a], seg[b, 0] + t[a, b] * (seg[b, 1] - seg[b, 0])
    return pair[0], pair[1], np.sqrt(best)


def distance_2d(inner, outer):
    p, q, d = nearest(inner[:, 0], outer)
    q2, p2, d2 = nearest(outer[:, 0], inner)
    if d2 < d:
        p, q, d = p2, q2, d2
    return p, q, d


def slice_record(soft, cloth, origin, axes, d):
    points = soft.reshape(-1, 2)
    center = (points.min(axis=0) + points.max(axis=0)) * .5
    rings = contours(soft)
    lining = contours(cloth)
    assert len(rings) == 1 and enclosed(rings[0], center)
    assert len(lining) == 2 and all(enclosed(loop, center) for loop in lining)
    r = np.linalg.norm(points - center, axis=1).max()
    _, _, ir = nearest(center, cloth)
    assert ir > r
    p, q, dist = distance_2d(soft, cloth)
    return dict(d=d, center=(origin + axes @ np.r_[center, -d]).tolist(),
                span=np.ptp(points, axis=0).tolist(), hand_max_radius=r,
                nearest_garment_radius=ir, clearance_lower_bound=ir - r,
                minimum_section_distance_BU=dist, pair_local_xy=[p.tolist(), q.tolist()],
                arm_loops=len(rings), concentric_garment_loops=len(lining),
                arm_segments=len(soft), garment_segments=len(cloth))


def hand_and_shell(hand, shell, side):
    origin, axes = frame(hand, side)
    sv = (shell['V'] - origin) @ axes
    sf = shell['F']
    near = (np.linalg.norm(sv[:, :2], axis=1) < .072) & (sv[:, 2] > -.08) & (sv[:, 2] < .035)
    sv, sf, keep = subset(sv, sf, near)
    sm = shell['I'][keep]
    mat = hand[side].astype('f8')
    v = (transform(hand['H'], mat) - origin) @ axes
    hv, hf, _ = subset(v, hand['HF'], v[:, 2] > -.067)
    gv = (transform(hand['G'], hand[side + 'G'].astype('f8')) - origin) @ axes
    gf = hand['GF']
    return origin, axes, (hv, hf), (gv, gf), (sv, sf, sm)


def baseline(hand, shell):
    result = {}
    prior = json.loads((E.parent / 'A03-baseline.json').read_text())['腕部研究']['样本']
    for side in 'RL':
        origin, axes, hs, gs, (sv, sf, sm) = hand_and_shell(hand, shell, side)
        first_glove = -gs[0][:, 2].max()
        rows = []
        for d in SECTIONS:
            soft, _ = slice_segments(*hs, -d)
            cloth, _ = slice_segments(sv, sf, -d)
            rows.append(slice_record(soft, cloth, origin, axes, d))
        error = {}
        for key in ['center', 'span', 'clearance_lower_bound', 'hand_max_radius', 'nearest_garment_radius']:
            error[key] = max(np.abs(np.array(r[key]) - b[key]).max()
                             for r, b in zip(rows, prior[side]['sections']))
        assert max(error.values()) < 1.e-6
        result[side] = dict(plane_origin=origin.tolist(), N=axes[:, 2].tolist(), axes_columns=axes.tolist(),
                            first_glove_projection=first_glove, sections=rows, max_delta_from_baseline_BU=error)
        print(side, rows[2], error, flush=True)
    save_json('remeasured.json', result)
    return result


def full_distances(hand, data, engine):
    v, f = data['V'], data['F']
    result = {}
    for key in 'HG':
        src = hand['L' if key == 'H' else 'LG'].astype('f8')
        mv = transform(hand[key], src)
        mf = hand[key + 'F']
        result[key] = engine.measure(v, f, mv, mf)
        result[key]['source_faces'] = len(mf)
        print(key, result[key], flush=True)
    save_json('distances.json', result)
    return result


def contact_endpoints(a, b):
    """Finite edge crossing with barycentric inclusion test on each other face."""
    e1, e2 = b[:, 1] - b[:, 0], b[:, 2] - b[:, 0]
    n = np.cross(e1, e2)
    w = np.einsum('ijk,ik->ij', a - b[:, 0, None], n)
    i, j = np.nonzero(w * np.roll(w, -1, axis=1) < 0)
    t = w[i, j] / (w[i, j] - w[i, (j + 1) % 3])
    p = a[i, j] + t[:, None] * (a[i, (j + 1) % 3] - a[i, j])
    x = p - b[i, 0]
    denom = np.einsum('ij,ij->i', n[i], n[i])
    u = np.einsum('ij,ij->i', np.cross(x, e2[i]), n[i]) / denom
    v = np.einsum('ij,ij->i', np.cross(e1[i], x), n[i]) / denom
    inside = (u >= -1e-11) & (v >= -1e-11) & (u + v <= 1 + 1e-11)
    return i[inside], p[inside]


def seam_test(t0, t1, origin, axes):
    from collections import Counter, defaultdict
    ends, graph = defaultdict(dict), defaultdict(set)
    xyz = {}
    for a, b in [(t0, t1), (t1, t0)]:
        ids, points = contact_endpoints(a, b)
        for i, key, p in zip(ids, np.rint(points * 1e10).astype('i8'), points):
            ends[i][tuple(key)] = p
    for ps in ends.values():
        if len(ps) == 2:
            a, b = ps
            graph[a].add(b)
            graph[b].add(a)
            xyz.update(ps)
    degree = Counter(map(len, graph.values()))
    bad = len(t0) - sum(len(x) == 2 for x in ends.values())
    groups, todo = [], set(graph)
    while todo:
        path, queue, perimeter = [], [todo.pop()], 0.
        while queue:
            a = queue.pop()
            path.append(xyz[a])
            for b in graph[a]:
                perimeter += .5 * float(np.linalg.norm(xyz[a] - xyz[b]))
                if b in todo:
                    todo.remove(b)
                    queue.append(b)
        positions = (np.asarray(path) - origin) @ axes
        d = -positions[:, 2]
        groups.append(dict(n=len(path), perimeter_BU=perimeter,
                           min_xyz=np.min(path, axis=0).tolist(), max_xyz=np.max(path, axis=0).tolist(),
                           d_range=[d.min(), d.max()], d_median=np.median(d)))
    groups.sort(key=lambda g: g['perimeter_BU'], reverse=True)
    return dict(pairs=len(t0), incomplete_pairs=bad, degree_count=degree,
                components=groups, loop_count=len(groups),
                single_loop=len(groups) == 1 and set(degree) == {2} and bad == 0)


def baked(hand, side, key, v=None):
    m = hand[side if key == 'H' else side+'G'].astype('f8')
    p = hand[key] if v is None else v
    return transform(p.astype('f8'), m).astype('f4')


def fit_seams(hand, body, engine, quick=False):
    out = {}
    v0, f0 = body['body_v'].astype('f8'), body['body_f']
    for side in 'LR':
        origin, axes = frame(hand, side)
        v1 = baked(hand, side, 'H').astype('f8')
        f1 = hand['HF'][:, [0,2,1]] if side == 'L' else hand['HF']
        if quick:
            v1, f1, _ = subset(v1, f1, (v1 - origin) @ axes[:, 2] >= -.050)
        pairs = engine.intersections(v0, f0, v1, f1)
        t0, t1 = v0[f0[pairs[:, 0].astype(int)]], v1[f1[pairs[:, 1].astype(int)]]
        out[side] = seam_test(t0, t1, origin, axes)
        out[side]['cross_count'] = int(pairs[:, 5].sum())
        out[side]['hand_faces'] = len(f1)
        out[side]['body_faces'] = len(f0)
        print(side, str(out[side])[:1250], flush=True)
    return out

def fit_check(hand, data, engine, inp=WORK/'support_K.npz', report='seam.json'):
    s = np.load(inp)
    out = fit_seams(hand, s, engine)
    out['format'] = 'Blender float32 baked XYZ, reversed L face winding'
    out['body_sha256'] = hashlib.sha256(s['body_v'].tobytes()).hexdigest()
    out['body_faces_sha256'] = hashlib.sha256(s['body_f'].tobytes()).hexdigest()
    out['cuff'] = engine.measure(data['V'], data['F'], s['body_v'], s['body_f'])
    for side in 'LR':
        out[side]['hand_sha256'] = hashlib.sha256(baked(hand, side, 'H').tobytes()).hexdigest()
    print('Minimum cuff gap', out['cuff'],flush=True)
    save_json(report,out)
    return out

def finite_rod(m, params, res=256):
    """Exact world ring orientation and chord count used by assembly.props."""
    axis = m[:3,:3] @ np.asarray(params['axis'], dtype='f8')
    unit = np.linalg.norm(axis)
    axis /= unit
    e = np.cross(axis, [0., 0., 1.])
    e /= np.linalg.norm(e)
    f = np.cross(axis, e)
    t = TAU * np.arange(res)[:, None] / res
    center = m[:3,:3] @ params['center'] + m[:3,3]
    radius, length = params['radius'] * unit, params['length'] * unit
    ring = radius * (e*np.cos(t) + f*np.sin(t))
    off = length * .5 * axis
    vertices = np.vstack((center-off+ring, center+off+ring)).astype('f4')
    faces = []
    for i in range(res):
        j = (i + 1) % res
        faces.extend([(i, j, j+res), (i, j+res, i+res)])
    for i in range(1, res-1):
        faces.extend([(0, i+1, i), (res, i+res, i+res+1)])
    return (vertices, np.array(faces, 'i4')), radius*(1-np.cos(np.pi/res))


def pose_checks(hand, data, body, engine):
    import sys
    sys.path.insert(0,str(E/'src'))
    from hand import deform
    v, f = data['V'], data['F']
    out = {}
    bverts, bfaces = body['body_v'], body['body_f']
    for name in ['open', 'half', 'rod']:
        hh, gg, meta = deform(hand['H'], hand['G'], name)
        h, g = baked(hand,'L','H',hh), baked(hand,'L','G',gg)
        hf, gf = hand['HF'][:, [0,2,1]], hand['GF'][:, [0,2,1]]
        record = dict(cuff_hand=engine.measure(v,f,h,hf),
                      cuff_glove=engine.measure(v,f,g,gf),
                      body_glove=engine.measure(bverts,bfaces,g,gf))
        if name == 'rod':
            rod, max_error = finite_rod(hand['L'].astype('f8'),meta)
            record.update(cuff_rod=engine.measure(v,f,*rod),rod_chord_error=max_error)
        record['hand_world_sha256']=hashlib.sha256(h.tobytes()).hexdigest()
        record['glove_world_sha256']=hashlib.sha256(g.tobytes()).hexdigest()
        out[name] = record
        print(name, [(k,a['distance_BU']) for k,a in record.items() if isinstance(a,dict)],flush=True)
        save_json('poses.json',out)
    return out


def rotated(v, center, axis, degrees):
    angle = np.radians(np.asarray(degrees,dtype='f8')).reshape(-1,1)
    p = v.astype('f8') - center
    turn = np.cross(axis,p)
    return (v + np.sin(angle)*turn + (1-np.cos(angle))*np.cross(axis,turn)).astype('f4')


def motion_checks(hand, data, body, engine):
    """Temporary static envelope checks, not a dynamic simulation or rig."""
    v, f = data['V'], data['F']
    jj = json.loads((E/'records/joints.json').read_text())['joints']
    elbow = np.asarray(jj['elbow.L']['xyz'])
    wrist = np.asarray(jj['wrist.L']['xyz'])
    flex_axis = np.asarray(jj['wrist.L']['axes_xyz'][0])
    longitudinal = wrist-elbow
    length = np.linalg.norm(longitudinal)
    twist_axis = longitudinal / length
    bverts, bfaces = body['body_v'], body['body_f']
    t = np.clip(((bverts-elbow)@twist_axis/length) / .57, 0., 1.)
    # Distal forearm vertices, cropped to a generous radius around its axis.
    # The closest unrelated body part is >.1 BU away from this axis.
    t[np.linalg.norm(np.cross(bverts-elbow,twist_axis),axis=1) > .05] = 0
    t *= t*(3-2*t)
    h, g = baked(hand,'L','H'), baked(hand,'L','G')
    hf, gf = hand['HF'][:,[0,2,1]], hand['GF'][:,[0,2,1]]
    assert min(((h-elbow)@twist_axis/length).min(),((g-elbow)@twist_axis/length).min()) > .57
    origin,axes=frame(hand,'L')
    def flex(p, angle):
        d = -(p - origin) @ axes[:,2]
        blend = np.clip((d - .046) / .026, 0, 1)
        return rotated(p,wrist,flex_axis,blend*blend*(3-2*blend)*angle)
    result = dict(elbow=elbow.tolist(),wrist=wrist.tolist(),positive_axis_elbow_to_wrist=twist_axis.tolist(),
                  flexion_axis=flex_axis.tolist(),local_2d_handedness='reflected before bake; rotations in right-handed world',
                  angles_deg={},body_sha256=hashlib.sha256(bverts.tobytes()).hexdigest())
    for name, angle in [('twist',a) for a in [-60,-30,30,60]] + [('flexion',a) for a in [-20,20]]:
        if name == 'twist':
            bv = rotated(bverts,elbow,twist_axis,t*angle)
            hv = rotated(h,elbow,twist_axis,angle)
            gv = rotated(g,elbow,twist_axis,angle)
        else:
            bv = bverts
            hv,gv = flex(h,angle),flex(g,angle)
        checks = dict(cuff_body=engine.measure(v,f,bv,bfaces), cuff_hand=engine.measure(v,f,hv,hf),
                      cuff_glove=engine.measure(v,f,gv,gf),body_glove=engine.measure(bv,bfaces,gv,gf))
        # Verify actual sleeve clearance and continued closed intersection.
        pairs=engine.intersections(bv,bfaces,hv,hf)
        t0,t1=bv[bfaces[pairs[:,0].astype(int)]].astype('f8'),hv[hf[pairs[:,1].astype(int)]].astype('f8')
        strict=pairs[:,5]==1
        # tri.cpp counts point/face pairs within 1e-10 BU as near contacts.
        # Keep those in a separate list; a strictly positive minimum distance
        # cannot provide a transverse segment of the skin intersection.
        near=[]
        for k in np.flatnonzero(~strict):
            test=engine.measure(t0[k],[[0,1,2]],t1[k],[[0,1,2]])
            assert test['cross']==0 and test['distance_BU']>0
            near.append(dict(ids=pairs[k,:2].astype(int).tolist(),distance_BU=test['distance_BU'],
                             tri_body=t0[k].tolist(),tri_hand=t1[k].tolist()))
        seam=seam_test(t0[strict],t1[strict],origin,axes)
        print(name,angle,[(k,a['distance_BU']) for k,a in checks.items()],seam['single_loop'],len(near),flush=True)
        checks['arm_hand_seam']={k:seam[k] for k in ['pairs','loop_count','single_loop','degree_count']}
        checks['arm_hand_seam'].update(near_pairs_in_1e_10=near,bvh_pairs=len(pairs))
        result['angles_deg'][f'{name}{angle:+d}']=checks
        save_json('motion.json',result)
    return result


def _read(collection, field, n=3, dtype='f4'):
    data=np.empty(n*len(collection),dtype)
    collection.foreach_get(field,data)
    return data.reshape(-1,n)


def _unit(x):
    return x / np.maximum(np.linalg.norm(x,axis=1,keepdims=True),1.e-30)


def _local_wrist_reference(side):
    rec=json.loads((OUT/'remeasured.json').read_text())[side]
    return np.asarray(rec['plane_origin']), np.asarray(rec['N'])


def _weights(points, triangles):
    a,b,c=triangles.transpose(1,0,2)
    e,g=b-a,c-a
    n=np.cross(e,g)
    den=np.einsum('ij,ij->i',n,n)
    assert np.all(den>1.e-30)
    p=np.einsum('ij,ij->i',np.cross(points-a,g),n)/den
    q=np.einsum('ij,ij->i',np.cross(e,points-a),n)/den
    w=np.column_stack((1.-p-q,p,q)).clip(0.,1.)
    return w/w.sum(1,keepdims=True)


def _angles(a,b):
    dots=np.einsum('ij,ij->i',_unit(a),_unit(b))
    return np.percentile(np.degrees(np.arccos(np.clip(dots,-1,1))),[50,95,100]).tolist()


def _body_patch(body_object, center, axis):
    import bpy
    ob=body_object.evaluated_get(bpy.context.evaluated_depsgraph_get())
    m=ob.data
    m.calc_loop_triangles()
    mat=np.asarray(ob.matrix_world,dtype='f8')
    v=transform(_read(m.vertices,'co'),mat)
    f=_read(m.loop_triangles,'vertices',3,'i4')
    d=(center-v)@axis
    keep=((d>.025)&(d<.043)&(np.linalg.norm(v-center,axis=1)<.063))[f].any(1)
    corners=_read(m.loop_triangles,'loops',3,'i4')[keep]
    normals=_read(m.corner_normals,'vector')[corners].astype('f8')@np.linalg.inv(mat[:3,:3])
    indices,inv=np.unique(f[keep],return_inverse=True)
    return v[indices],inv.reshape(-1,3),normals


def match_normals(hand_obj, body_obj, side='L'):
    """Blender 5.3. Call on a separate, welded smooth hand with automatic normals.

    Only d=.031–.041 BU of the wrist gets explicit normals. Zero vectors ask
    Blender to use live automatic normals on every other vertex. The entire
    selected wrist band is outside all H02-S shape-key motion. No modifiers,
    materials, transforms, topology, UVs or coordinates are changed.
    """
    import bpy
    from mathutils.bvhtree import BVHTree
    assert side in ('L','R')
    bpy.context.view_layer.update()
    center,axis=_local_wrist_reference(side)
    src,tri,normals=_body_patch(body_obj,center,axis)
    tree=BVHTree.FromPolygons(src.tolist(),tri.tolist(),all_triangles=True)
    target=hand_obj.data
    mat=np.asarray(hand_obj.matrix_world,dtype='f8')
    assert np.linalg.det(mat[:3,:3])>0
    verts=_read(target.vertices,'co')
    projection=(center-mat[:3,3])@axis-verts@(mat[:3,:3].T@axis)
    take=np.flatnonzero((projection>.031)&(projection<.041))
    assert len(take)>0
    d=projection[take]
    # Confirm all shape keys retain the calibrated band exactly.
    checked={}
    if target.shape_keys:
        for key in target.shape_keys.key_blocks:
            points=_read(key.data,'co')[take]
            err=float(np.max(np.abs(points-verts[take])))
            assert err<1.e-7, (key.name,err)
            checked[key.name]=err
    query=transform(verts[take],mat)
    closest=np.empty_like(query)
    ids=np.empty(len(query),'i4')
    for i,p in enumerate(query):
        foot,_,index,_=tree.find_nearest(p)
        closest[i]=foot
        ids[i]=index
    w=_weights(closest,src[tri[ids]])
    goals=_unit(np.einsum('ij,ijk->ik',w,normals[ids])@mat[:3,:3])
    before=_unit(_read(target.vertex_normals,'vector')[take].astype('f8'))
    def ramp(x):
        t=x.clip(0.,1.)
        return t*t*(3.-2.*t)
    weight=(ramp((d-.031)/.0027)*ramp((.041-d)/.0046))[:,None]
    active=weight[:,0]>.999999
    assert active.any()
    cosine=np.einsum('ij,ij->i',before,goals)
    assert np.min(cosine)>.6, ('unexpected wrist orientation',float(np.min(cosine)))
    custom=np.zeros_like(verts)
    custom[take]=_unit(before+weight*(goals-before))
    assert np.isfinite(custom[take]).all()
    target.normals_split_custom_set_from_vertices(custom)
    target.update()
    bpy.context.view_layer.update()
    return dict(side=side, vertices=len(take), automatic=len(verts)-len(take),
                stationary_keys_max_delta=checked, source_faces=len(tri),
                fully_weighted=int(active.sum()), d_range_BU=[float(d.min()),float(d.max())],
                prior_angle_deg_median_p95_max=_angles(before[active],goals[active]),
                query_surface_offset_max_BU=float(np.linalg.norm(query-closest,axis=1).max()))


def verify_normals(hand_obj, body_obj, side='L'):
    """Read-only post-reopen angular test at the skin contact curve.

    Covers contact in the calibrated band d=.030 to .040. Full-body, both-hand
    coverage remains independently available in fit_check and seam.json.
    """
    import bpy
    import hair_check
    bpy.context.view_layer.update()
    center,axis=_local_wrist_reference(side)
    bv,bf,bn=_body_patch(body_obj,center,axis)
    ob=hand_obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    m=ob.data
    assert len(m.polygons)*3==len(m.loops)
    mat=np.asarray(ob.matrix_world,dtype='f8')
    verts=_read(m.vertices,'co')
    d=(center-mat[:3,3])@axis-verts@(mat[:3,:3].T@axis)
    ids=(d>.030)&(d<.040)
    faces=_read(m.loops,'vertex_index',1,'i4').reshape(-1,3)
    valid=ids[faces].any(1)
    src=np.flatnonzero(valid)
    u,inv=np.unique(faces[valid],return_inverse=True)
    hf=inv.reshape(-1,3)
    hv=transform(verts[u],mat)
    lib=hair_check._geom()
    stats,pairs=lib.Mesh(bv,bf).check(lib.Mesh(hv,hf),overlap_only=True,contact_cap=40000)
    assert len(pairs)==stats['contacts']
    i,j=pairs[pairs[:,5]>0,:2].astype('i4').T
    a,b=bv[bf[i]],hv[hf[j]]
    seam=seam_test(a,b,center,np.asarray(json.loads((OUT/'remeasured.json').read_text())[side]['axes_columns']))
    ua,pa=contact_endpoints(a,b)
    ub,pb=contact_endpoints(b,a)
    rows=np.r_[ua,ub]
    result=dict(side=side, single_loop=seam['single_loop'], loop_count=seam['loop_count'],
                cross_count=len(i),near_only=len(pairs)-len(i), angle_deg_median_p95_max=None,
                vertices_within_band=int(ids.sum()), custom_normals=bool(m.has_custom_normals))
    if len(i)==0 or not np.array_equal(np.sort(rows),np.repeat(np.arange(len(i)),2)):
        return result
    points=np.concatenate((pa,pb))[np.argsort(rows)].reshape(-1,2,3)
    hn=_read(m.corner_normals,'vector').reshape(-1,3,3)[src[j]].astype('f8')@np.linalg.inv(mat[:3,:3])
    projection=[]
    for tri,n in ((a,bn[i]),(b,hn)):
        projection.append(np.vstack([np.einsum('ij,ijk->ik',_weights(p,tri),n)
                                     for p in (points[:,0],points[:,1],points.mean(1))]))
    result.update(angle_deg_median_p95_max=_angles(*projection),samples=3*len(i))
    return result


if __name__ == '__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('tasks',nargs='*',default=['cuff','baseline','seams','poses','motions'])
    parser.add_argument('--body',type=Path,default=WORK/'support_K.npz')
    args=parser.parse_args()
    OUT.mkdir(exist_ok=True, parents=True)
    hand = np.load(WORK / 'hand.npz')
    engine = Distance()
    if 'cuff' in args.tasks or 'baseline' in args.tasks:
        shell = np.load(WORK / 'shell.npz')
        if 'cuff' in args.tasks:
            make_cuff(hand,shell,engine)
        if 'baseline' in args.tasks:
            baseline(hand,shell)
            full_distances(hand,np.load(OUT/'cuff.npz'),engine)
    data = np.load(OUT/'cuff.npz')
    if 'seams' in args.tasks:
        fit_check(hand,data,engine,args.body)
    if 'poses' in args.tasks:
        pose_checks(hand,data,np.load(args.body),engine)
    if 'motions' in args.tasks:
        motion_checks(hand,data,np.load(args.body),engine)


