"""Blender 5.3 · E01 independent body inspection, read-only in object mode.

inspect_body(body, Path(...)/"qa/mesh/body.json") returns a short summary.
Indices are zero-based, refer to the respective Blender mesh, and all geometric
quantities use world BU. Only the requested mesh is tested against itself.
"""
import hashlib
import json
from pathlib import Path

import bpy
import numpy as np


EPS = 1e-10  # BU, contact tolerance
MIN_AREA = 1e-14  # BU²
SAMPLES = 12


def _read(collection, field, width=1, dtype=np.int32):
    a = np.empty(len(collection) * width, dtype)
    if len(a):
        collection.foreach_get(field, a)
    return a if width == 1 else a.reshape(-1, width)


def _norm(v):
    return np.linalg.norm(v, axis=-1)


def _unit(v):
    d = _norm(v)[..., None]
    return np.divide(v, d, out=np.zeros_like(v), where=d > 0)


def _dot(a, b):
    return np.einsum('...i,...i->...', a, b)


def _roots(count, left, right):
    # Parallel union by minimum index, with shortcutting to each tree's root.
    ids = np.arange(count, dtype=np.int32)
    parent = ids.copy()
    while left.size:
        a, b = parent[left], parent[right]
        different = a != b
        if not different.any():
            break
        a, b = a[different], b[different]
        np.minimum.at(parent, np.maximum(a, b), np.minimum(a, b))
        while not np.array_equal(parent[parent], parent):
            parent = parent[parent]
        left, right = a, b
    return ids[parent == ids]


def _box_pairs(lo, hi):
    """Conservative double-precision broad phase, one unordered pair per leaf.

    Morton ordering affects throughput only. Bounds at every node are unions
    of the true triangle boxes, even for coincident keys and elongated faces.
    """
    if len(lo) < 2:
        return
    c = lo + hi
    cell = ((c - c.min(0)) * 1023 / np.maximum(np.ptp(c, axis=0), EPS)).astype(np.uint32)
    keys = np.zeros(len(c), np.uint32)
    for bit in range(10):
        for axis in range(3):
            keys |= (cell[:, axis] >> bit & 1) << (3 * bit + axis)
    order = np.argsort(keys, kind='stable').astype(np.int32)
    levels = [(lo[order], hi[order])]
    while len(levels[-1][0]) > 1:
        a, b = levels[-1]
        l, h = a[::2].copy(), b[::2].copy()
        k = len(a) // 2
        l[:k] = np.minimum(l[:k], a[1::2])
        h[:k] = np.maximum(h[:k], b[1::2])
        levels.append((l, h))
    zero = np.zeros(1, np.int32)
    stack = [(len(levels) - 1, zero, zero)]
    ci, cj = np.array([[0, 0, 1, 1], [0, 1, 0, 1]], np.int32)
    while stack:
        level, i, j = stack.pop()
        if not level:
            yield order[i], order[j]
            continue
        level -= 1
        a, b = levels[level]
        i = (i[:, None] * 2 + ci).ravel()
        j = (j[:, None] * 2 + cj).ravel()
        valid = (i <= j if level else i < j) & (j < len(a))
        i, j = i[valid], j[valid]
        keep = np.ones(len(i), bool)
        for axis in range(3):
            keep &= (a[i, axis] <= b[j, axis] + EPS) & (a[j, axis] <= b[i, axis] + EPS)
        i, j = i[keep], j[keep]
        for first in range(0, len(i), 16384):
            stack.append((level, i[first:first + 16384], j[first:first + 16384]))


def _interval(triangle, distance, axis):
    """Interval of intersection with a cutting plane, projected onto its line."""
    p = _dot(triangle, axis[:, None])
    next_d = np.roll(distance, -1, axis=1)
    edge = distance - next_d
    valid = (distance * next_d <= 0) & (edge != 0)
    t = np.divide(distance, edge, out=np.zeros_like(edge), where=valid)
    x = p + t * (np.roll(p, -1, axis=1) - p)
    return np.where(valid, x, np.inf).min(1), np.where(valid, x, -np.inf).max(1)


def _triangle_contacts(a, b):
    """Separating axis test including in-plane axes for coplanar triangles."""
    ea = np.roll(a, -1, axis=1) - a
    eb = np.roll(b, -1, axis=1) - b
    na = _unit(np.cross(ea[:, 0], ea[:, 1]))
    nb = _unit(np.cross(eb[:, 0], eb[:, 1]))
    da = _dot(b - a[:, :1], na[:, None])
    db = _dot(a - b[:, :1], nb[:, None])
    lo = np.maximum(da.min(1), db.min(1))
    hi = np.minimum(da.max(1), db.max(1))
    keep = np.flatnonzero((lo <= EPS) & (hi >= -EPS))
    if not keep.size:
        return keep, keep, keep, keep
    x = a[keep] - a[keep, :1]
    y = b[keep] - a[keep, :1]
    u = _unit(ea[keep])
    v = _unit(eb[keep])
    axes = np.concatenate((
        np.cross(u[:, :, None], v[:, None]).reshape(len(keep), 9, 3),
        np.cross(na[keep, None], u),
        np.cross(nb[keep, None], v),
    ), axis=1)
    # Using unnormalised axes avoids division by nearly zero for parallel edges.
    tx, ty = x @ axes.transpose(0, 2, 1), y @ axes.transpose(0, 2, 1)
    gap = np.maximum(tx.min(1) - ty.max(1), ty.min(1) - tx.max(1))
    tolerance = EPS * _norm(axes)
    sat = (gap <= tolerance).all(1)
    hit = keep[sat]
    crossing = (lo[hit] < -EPS) & (hi[hit] > EPS)
    # A common endpoint may occur even if both planes cut through both faces.
    # Only a positive overlap along the line counts as a proper crossing.
    k = hit[crossing]
    if k.size:
        direction = _unit(np.cross(na[k], nb[k]))
        l1, h1 = _interval(a[k], db[k], direction)
        l2, h2 = _interval(b[k], da[k], direction)
        crossing[crossing] = np.minimum(h1, h2) - np.maximum(l1, l2) > EPS
    coplanar = (np.abs(da[hit]).max(1) <= EPS) & (np.abs(db[hit]).max(1) <= EPS)
    overlap = coplanar & (gap[sat, 9:] < -tolerance[sat, 9:]).all(1)
    return hit, crossing, coplanar, overlap


def _witness(a, b):
    """Clip A to the triangular prism about B and intersect with B's plane."""
    n = _unit(np.cross(b[1] - b[0], b[2] - b[0]))
    poly = list(a)
    for p, q in zip(b, np.roll(b, -1, axis=0)):
        inward = _unit(np.cross(n, q - p))
        clipped = []
        for i, s in enumerate(poly):
            t = poly[i - 1]
            ds, dt = (s - p) @ inward, (t - p) @ inward
            if ds * dt < 0:
                clipped.append(s + (t - s) * (ds / (ds - dt)))
            if ds >= -EPS:
                clipped.append(s)
        poly = clipped
    points = []
    for i, s in enumerate(poly):
        t = poly[i - 1]
        ds, dt = (s - b[0]) @ n, (t - b[0]) @ n
        if abs(ds) <= EPS:
            points.append(s)
        if ds * dt < 0:
            points.append(s + (t - s) * (ds / (ds - dt)))
    return np.mean(points, axis=0).tolist() if points else None


def _intersections(pts, tri, face, area):
    valid = np.flatnonzero(area > MIN_AREA)
    xyz = pts[tri[valid]]
    lo, hi = xyz.min(1), xyz.max(1)
    del xyz
    count = checked = crossing = coplanar = overlaps = 0
    examples = []
    for x, y in _box_pairs(lo, hi):
        x, y = valid[x], valid[y]
        # Compare indices, not positions. Distinct vertices at identical
        # locations still represent a geometric contact.
        disjoint = ~(tri[x, :, None] == tri[y, None, :]).any((1, 2))
        x, y = x[disjoint], y[disjoint]
        if not x.size:
            continue
        checked += len(x)
        hit, cross, flat, overlap = _triangle_contacts(pts[tri[x]], pts[tri[y]])
        count += len(hit)
        crossing += int(cross.sum())
        coplanar += int(flat.sum())
        overlaps += int(overlap.sum())
        for k, h in enumerate(hit[:SAMPLES - len(examples)]):
            i, j = x[h], y[h]
            examples.append(dict(
                triangles=[int(i), int(j)], faces=[int(face[i]), int(face[j])],
                vertex_ids=[tri[i].tolist(), tri[j].tolist()],
                kind=('cross' if cross[k] else 'coplanar_overlap' if overlap[k]
                      else 'coplanar_touch' if flat[k] else 'touch'),
                point_BU=_witness(pts[tri[i]], pts[tri[j]]),
                centers_BU=pts[tri[[i, j]]].mean(1).tolist(),
            ))
    return dict(self_intersections=count, strict_crossings=crossing,
                coplanar_contacts=coplanar, coplanar_overlaps=overlaps,
                other_contacts=count - crossing - coplanar,
                candidate_pairs_checked=checked, examples=examples)


def _inspect(mesh, matrix):
    mat = np.asarray(matrix, np.float64)
    linear = mat[:3, :3]
    det = float(np.linalg.det(linear))
    pts = _read(mesh.vertices, 'co', 3, np.float32) @ linear.T + mat[:3, 3]
    edge = _read(mesh.edges, 'vertices', 2)
    corner = _read(mesh.loops, 'vertex_index')
    edge_id = _read(mesh.loops, 'edge_index')
    start = _read(mesh.polygons, 'loop_start')
    size = _read(mesh.polygons, 'loop_total')
    nv, ne, nf = len(pts), len(edge), len(size)
    data = dict(vertices=nv, edges=ne, faces=nf, quads=int((size == 4).sum()),
                face_sizes={int(k): int(v) for k, v in zip(*np.unique(size, return_counts=True))},
                euler=nv-ne+nf, determinant=det if np.isfinite(det) else None,
                issues=[], warnings=[], locations={}, ok=False)
    locations = data['locations']

    def check(key, count, *, warning=False):
        data[key] = int(count)
        if count:
            data['warnings' if warning else 'issues'].append(key)

    def mark(key, mask, kind, ids=None, *, warning=False):
        bad = np.flatnonzero(mask)
        check(key, len(bad), warning=warning)
        if bad.size:
            rows = []
            for index in bad[:SAMPLES]:
                verts = [int(index)] if ids is None else ids[index].tolist()
                rows.append({kind: int(index), 'vertex_ids': verts,
                             'center_BU': pts[verts].mean(0).tolist()})
            locations[key] = rows

    if not (nv and ne and nf):
        data['issues'].append('empty_mesh')
        return data
    bad = np.flatnonzero(~np.isfinite(pts).all(1))
    if bad.size or not np.isfinite(det):
        check('invalid_vertices', len(bad))
        locations['invalid_vertices'] = bad[:SAMPLES].tolist()
        if not np.isfinite(det):
            data['issues'].append('nonfinite_transform')
        return data
    if det <= 0:
        data['issues'].append('reflected_or_singular_transform')
    data['bbox_BU'] = [pts.min(0).tolist(), pts.max(0).tolist()]
    digest = hashlib.sha256()
    for array in (edge, start, corner):
        digest.update(array.astype('<i4', copy=False).tobytes())
    data['indexed_topology_sha256'] = digest.hexdigest()
    data['positions_world_f64_sha256'] = hashlib.sha256(pts.astype('<f8', copy=False).tobytes()).hexdigest()

    # Check edge incidence, opposite traversal, isolated vertices and pinch points.
    roots = _roots(nv, edge[:, 0], edge[:, 1])
    data['components'] = len(roots)
    if len(roots) != 1:
        data['issues'].append('components')
        locations['component_seeds'] = [dict(vertex=int(v), point_BU=pts[v].tolist()) for v in roots[:SAMPLES]]
    _, unique = np.unique(pts, axis=0, return_index=True)
    repeated = np.ones(nv, bool)
    repeated[unique] = False
    mark('duplicate_vertices', repeated, 'vertex')
    degree = np.bincount(edge.ravel(), minlength=nv)
    data['valence'] = {int(k): int(v) for k, v in zip(*np.unique(degree, return_counts=True))}
    mark('loose_vertices', degree == 0, 'vertex')
    mark('high_valence_vertices', degree > 5, 'vertex', warning=True)
    mark('zero_length_edges', _norm(pts[edge[:, 0]] - pts[edge[:, 1]]) <= EPS, 'edge', edge)
    incidence = np.bincount(edge_id, minlength=ne)
    mark('loose_edges', incidence == 0, 'edge', edge)
    mark('boundary_edges', incidence == 1, 'edge', edge)
    mark('overfull_edges', incidence > 2, 'edge', edge)
    check('nonmanifold_edges', (incidence != 2).sum())
    following = np.arange(1, len(corner) + 1, dtype=np.int32)
    following[start + size - 1] = start
    forward = corner < corner[following]
    direction_count = np.bincount(edge_id[forward], minlength=ne)
    winding = (incidence == 2) & (direction_count != 1)
    mark('inconsistent_winding_edges', winding, 'edge', edge)
    paired = np.argsort(edge_id, kind='stable').astype(np.int32)
    i = np.flatnonzero(edge_id[paired][:-1] == edge_id[paired][1:])
    left, right = paired[i], paired[i+1]
    if np.all(incidence == 2) and not winding.any():
        # Each vertex of a closed manifold must have exactly one corner fan.
        fans = _roots(len(corner), np.r_[left, right], following[np.r_[right, left]])
        mark('nonmanifold_vertices', np.bincount(corner[fans], minlength=nv) != 1, 'vertex')
        if data['euler'] != 2:
            data['issues'].append('unexpected_euler')
    else:
        data['nonmanifold_vertices'] = None  # fan traversal requires closed, consistent winding

    mesh.calc_loop_triangles()
    tri = _read(mesh.loop_triangles, 'vertices', 3)
    face = _read(mesh.loop_triangles, 'polygon_index')
    data['triangles'] = len(tri)
    if not len(tri) or len(tri) != int((size - 2).sum()):
        data['issues'].append('unexpected_tessellation')
        return data
    a, b, c = (pts[tri[:, k]] for k in range(3))
    normal = np.cross(b - a, c - a)
    area = .5 * _norm(normal)
    mark('degenerate_triangles', area <= MIN_AREA, 'triangle', tri)
    check('degenerate_faces', (np.bincount(face, weights=area, minlength=nf) <= MIN_AREA).sum())
    data.update(area_BU2=float(area.sum()), min_triangle_area_BU2=float(area.min()),
                median_triangle_area_BU2=float(np.median(area)))
    # Oriented tetrahedra about a nearby origin improve numerical conditioning.
    ref = pts.mean(0)
    volume = _dot(a - ref, normal) / 6
    total = float(volume.sum())
    data['signed_volume_BU3'] = total
    if total <= 0:
        data['issues'].append('nonpositive_signed_volume')
    elif not data['issues']:
        data['uniform_volume_center_BU'] = (np.einsum('i,ij->j', volume, a + b + c + ref) / (4*total)).tolist()
    del a, b, c
    fn = _unit(np.stack([np.bincount(face, weights=axis, minlength=nf) for axis in normal.T], axis=1))
    mark('opposed_tessellation', _dot(fn[face], normal) <= 0, 'triangle', tri, warning=True)
    loop_face = np.repeat(np.arange(nf, dtype=np.int32), size)
    edge_angle_cos = _dot(fn[loop_face[left]], fn[loop_face[right]])
    if len(edge_angle_cos):
        data['max_adjacent_angle_deg'] = float(np.degrees(np.arccos(np.clip(edge_angle_cos.min(), -1, 1))))
    sharp = np.zeros(ne, bool)
    sharp[edge_id[left[edge_angle_cos < -0.2588190451]]] = True  # >105° across edge
    mark('sharp_folds', sharp, 'edge', edge, warning=True)
    cn = _read(mesh.corner_normals, 'vector', 3, np.float32)
    data['has_custom_normals'] = bool(mesh.has_custom_normals)
    if len(cn) == len(corner):
        invalid = (~np.isfinite(cn).all(1)) | (np.abs(_norm(cn) - 1) > .001)
        mark('invalid_corner_normals', invalid, 'corner', corner[:, None])
        if abs(det) > 0:
            cosine = _dot(_unit(cn @ np.linalg.inv(linear)), fn[loop_face])
            mark('backfacing_corner_normals', cosine <= 0, 'corner', corner[:, None], warning=True)
    else:
        data['issues'].append('missing_corner_normals')
    contacts = _intersections(pts, tri, face, area)
    locations['self_intersections'] = contacts.pop('examples')
    data.update(contacts)
    if data['self_intersections']:
        data['issues'].append('self_intersections')
        data.pop('uniform_volume_center_BU', None)
    data['ok'] = not data['issues']
    return data


def inspect_body(obj, outpath):
    """Write full evidence and return concise base/evaluated measurements."""
    if obj.type != 'MESH' or obj.mode != 'OBJECT':
        raise ValueError("inspect_body expects one Blender mesh in Object Mode")
    depsgraph = bpy.context.evaluated_depsgraph_get()
    evaluated = obj.evaluated_get(depsgraph)
    report = dict(
        object=obj.name, blender=bpy.app.version_string, frame=bpy.context.scene.frame_current,
        graph=depsgraph.mode, evaluated_in_graph=bool(evaluated.is_evaluated),
        scope='单对象自检，坐标为世界 BU。排除共享顶点编号的三角面对，退化三角面单独计错。'
        '相交数含接触与共面贴叠。均匀密度体心仅针对本对象。法线和锐折提示需结合所在区域复核。',
        limits=dict(contact_BU=EPS, degenerate_area_BU2=MIN_AREA, sample_count=SAMPLES),
        modifiers=[dict(type=m.type, viewport=m.show_viewport, render=m.show_render,
                        levels=getattr(m, 'levels', None), render_levels=getattr(m, 'render_levels', None))
                   for m in obj.modifiers],
        base=_inspect(obj.data, obj.matrix_world),
        evaluated=_inspect(evaluated.data, evaluated.matrix_world),
    )
    # Hidden or excluded objects may silently return the original control cage.
    # Never report such a mesh as validated subdivided geometry.
    ev = report['evaluated']
    if not report['evaluated_in_graph']:
        ev['issues'].append('missing_evaluated_object')
    active = [m for m in obj.modifiers if (m.show_render if depsgraph.mode == 'RENDER' else m.show_viewport)]
    if len(active) == 1 and active[0].type == 'SUBSURF':
        levels = active[0].render_levels if depsgraph.mode == 'RENDER' else active[0].levels
        if levels:
            report['expected_subsurf_faces'] = len(obj.data.loops) * 4 ** (levels - 1)
            if ev['faces'] != report['expected_subsurf_faces']:
                ev['issues'].append('unexpected_subdivision_level')
    ev['ok'] = not ev['issues']
    report['ok'] = report['base']['ok'] and ev['ok']
    report['viewport_render_settings_differ'] = any(
        m['viewport'] != m['render'] or (m['type'] == 'SUBSURF' and m['levels'] != m['render_levels'])
        for m in report['modifiers'])
    out = Path(outpath)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False) + '\n', encoding='utf-8')
    keys = ('ok', 'vertices', 'faces', 'quads', 'triangles', 'components', 'boundary_edges',
            'nonmanifold_edges', 'inconsistent_winding_edges', 'degenerate_triangles',
            'self_intersections', 'signed_volume_BU3', 'issues', 'warnings')
    return {'ok': report['ok'], 'viewport_render_settings_differ': report['viewport_render_settings_differ'],
            **{k: {key: report[k].get(key) for key in keys} for k in ('base', 'evaluated')}}
