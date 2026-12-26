"""Static E02-F01 audit of both local foot-to-calf patches. No DCC, model or network access."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components, dijkstra
from scipy.spatial import cKDTree

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[1]
GROUND = 0.018
RING_SIZE = 96


def require(ok, message):
    if not ok:
        raise ValueError(message)


def local(v, side):
    return v.astype(np.float64) * [1, 1 if side == "L" else -1, 1] - [
        0, .0667 if side == "L" else .0674, GROUND]


def load(prefix, side):
    path = (PROJECT / f"{prefix}{side}.npz").resolve()
    require(path.is_relative_to(PROJECT), "Use an NPZ under E02-F01")
    with np.load(path, allow_pickle=False) as a:
        data = {key: a[key] for key in a}
    data["path"] = str(path.relative_to(PROJECT))
    data["sha256"] = sha256(path.read_bytes()).hexdigest()
    return data


def unit(vector):
    length = np.linalg.norm(vector, axis=-1, keepdims=True)
    require(np.all(length > 0), "Zero-length vector")
    return vector / length


def dot(a, b):
    return np.einsum("...i,...i->...", a, b)


def angle(a, b):
    return np.degrees(np.arccos(np.clip(dot(a, b), -1., 1.)))


def stats(v):
    return dict(zip(["min", "p01", "median", "p95", "p99", "max"],
                    np.percentile(v, [0, 1, 50, 95, 99, 100]).tolist()))


def cycles(edges, n):
    """Count loops after checking degree 2 at every incident point."""
    ids, ij, counts = np.unique(edges.ravel(), return_inverse=True, return_counts=True)
    require(len(ids) == n and np.all(counts == 2), "Irregular ring")
    a, b = ij.reshape(-1, 2).T
    graph = coo_matrix((np.ones(n), (a, b)), shape=(n, n))
    return connected_components(graph, directed=False, return_labels=False)


def topology(q, n, old, new):
    require(q.shape == (22336, 4) and n == 22385, "Unexpected E02 patch sizes")
    require(np.all((q >= 0) & (q < n)), "Quad index outside patch")
    keys = np.sort(q, axis=1)
    require(len(np.unique(keys, axis=0)) == len(q) and np.all(np.diff(keys, axis=1)),
            "Duplicate or degenerate quad")
    a, b = q.ravel(), np.roll(q, -1, axis=1).ravel()
    key = np.minimum(a, b).astype("i8") * n + np.maximum(a, b)
    ordered = np.argsort(key)
    unique, start, counts = np.unique(key[ordered], return_index=True, return_counts=True)
    require(np.all(counts <= 2), "Non-manifold edge")
    j, k = ordered[start[counts == 2]], ordered[start[counts == 2] + 1]
    require(np.all(a[j] == b[k]) and np.all(b[j] == a[k]), "Winding inconsistency")
    edges = np.array(divmod(unique, n)).T
    boundary = edges[counts == 1]
    require(len(boundary) == RING_SIZE and cycles(boundary, RING_SIZE) == 1,
            "The upper calf cut must be the sole boundary")
    top = np.unique(boundary.ravel())
    require(np.all(old[top, 2] > .33) and np.array_equal(old[top], new[top]),
            "Cut-off was moved or boundary is lower than expected")
    graph = coo_matrix((np.ones(len(edges)), edges.T), shape=(n, n)).tocsr()
    rings = dijkstra(graph, indices=top, unweighted=True, directed=False, min_only=True)
    require(np.isfinite(rings).all() and n - len(edges) + len(q) == 1,
            "Expected one connected disk per local export")
    # A surface link has a single cycle at each interior vertex and one path at the cut.
    # Each directed edge corner is one link node. Matching incoming and outgoing
    # half-edges across an interior edge connects the two face corners at each end.
    step = np.arange(4 * len(q)).reshape(-1, 4)[:, [1, 2, 3, 0]].ravel()
    src, dst = np.r_[j, k], np.r_[step[k], step[j]]
    require(np.all(a[src] == a[dst]), "Incorrect vertex fan indices")
    link = coo_matrix((np.ones(len(src)), (src, dst)), shape=(len(a), len(a)))
    fans = connected_components(link, directed=False, return_labels=False)
    require(fans == n, "Disconnected vertex fan")
    degree = np.bincount(edges.ravel(), minlength=n)
    interiors = rings > 0
    require(np.all(degree[top] == 3), "Broken boundary strip")
    hist = dict(zip(*[x.tolist() for x in np.unique(degree[interiors], return_counts=True)]))
    require(hist == {3: 20, 4: 22261, 6: 8}, "Unexpected mesh valence pattern")
    rings = rings.astype("i4")
    depths = rings[edges]
    same = edges[depths[:, 0] == depths[:, 1]]
    bridges = edges[depths[:, 0] != depths[:, 1]]
    bridge_rows = np.min(rings[bridges], axis=1)
    row_sizes = np.bincount(rings)
    strip = int(np.flatnonzero(row_sizes != RING_SIZE)[0])
    for r in range(strip):
        row_edges = same[rings[same[:, 0]] == r]
        require(cycles(row_edges, RING_SIZE) == 1, f"Non-cyclic strip row {r}")
        if r < strip - 1:
            joining = bridges[bridge_rows == r]
            require(len(joining) == RING_SIZE and np.unique(joining).size == 2 * RING_SIZE,
                    f"Missing or branching bridge {r}")
    poles = np.flatnonzero(interiors & (degree != 4))
    require(np.all(new[poles, 0] > .068) and np.all(new[poles, 2] < .018),
            "Pole outside toe region")
    changed = np.any(old != new, axis=1)
    first = int(rings[changed].min()) if changed.any() else int(rings.max()) + 1
    require(first >= 3, "Insufficient untouched transition rings")
    report = dict(vertices=n, quads=len(q), edges=len(edges), connected_components=1,
                  cut_loops=1, cut_vertices=len(top), chi=1, vertex_fans=fans,
                  interior_valence=hist, full_96_vertex_rings=strip,
                  first_changed_ring_zero_based=first if changed.any() else None,
                  fixed_vertices_at_top=int((rings < first).sum()),
                  changes=int(changed.sum()), cut_world_z_BU=stats(old[top, 2] + GROUND),
                  max_changed_old_world_z_BU=float(old[changed, 2].max() + GROUND) if changed.any() else None,
                  max_changed_new_world_z_BU=float(new[changed, 2].max() + GROUND) if changed.any() else None,
                  max_shift_BU=float(np.linalg.norm(new - old, axis=1).max()),
                  max_top_19_shift_BU=float(np.linalg.norm((new-old)[rings < 19], axis=1).max()))
    return report, edges, np.c_[j // 4, k // 4], np.c_[a[j], b[j]], rings


def toes(g, cur, new, edges):
    """Trace each branch from its inherited 32-vertex root. Branch boundaries overlap."""
    roots, plate_counts, bands = [], [], []
    labels = g["parent"][::2]
    require(np.array_equal(labels, g["parent"][1::2]), "Original split parent mismatch")
    active, source = None, None
    if "uvw" in cur:
        # Sample the continuous F01 parameter region on vertices. Its smoothstep is
        # the same one used by finish.shape_group for the plate before edge tint.
        h, u, gate = cur["uvw"].astype(float).T
        require(np.all((gate >= 0) & (gate <= 1)), "Invalid parameter gate")
        r = (np.abs(h)**2.71 + np.abs(u)**2.71)**(1 / 2.71)
        a = np.clip((1.045 - r) / (1.045 - .877), 0, 1)
        active = a * a * (3 - 2 * a) * gate >= .5
        source = "F01 parameter vertex samples"
    elif "nail" in cur:
        active = cur["nail"][:, 0] >= .5
        source = "F01 Nail vertex samples"
    if active is not None:
        graph = coo_matrix((np.ones(len(edges)), edges.T), shape=(len(new), len(new))).tocsr()
        islands = connected_components(graph[active][:, active], directed=False, return_labels=False)
        require(islands == 5, "Expected one connected plate per digit")
    for i in range(5):
        lo = 648 + 92 * i
        q = g["q"][(labels >= lo) & (labels < lo + 92)]
        ids = np.unique(q)
        e, degree = np.unique(np.sort(np.c_[q.ravel(), np.roll(q, 1, 1).ravel()], axis=1),
                              axis=0, return_counts=True)
        cut = e[degree == 1]
        require(len(ids) == 1489 and len(q) == 1472 and cycles(cut, 32) == 1, "Broken digit patch")
        root = np.unique(cut)
        roots.append(root)
        graph = coo_matrix((np.ones(len(e)), e.T), shape=(len(new), len(new))).tocsr()
        d = dijkstra(graph, directed=False, unweighted=True, indices=root, min_only=True)
        counts = np.bincount(d[ids].astype(int))
        require(counts.tolist() == [32] * 45 + [24, 16, 8, 1], "Unexpected digit row sizes")
        for row in range(45):
            require(cycles(e[(d[e] == row).all(axis=1)], 32) == 1, "Non-cyclic digit row")
        band = dict(digit=i+1, rings_of_32=45, tip_rows=[24, 16, 8, 1], quads=len(q),
                    root_local_bounds_BU=[new[root].min(0).tolist(), new[root].max(0).tolist()])
        if active is not None:
            plate = ids[active[ids]]
            require(len(plate) and np.min(d[plate]) > 0, "Plate missing or crossing its root")
            plate_counts.append(len(plate))
            band.update(plate_vertices=len(plate), plate_first_row=int(np.min(d[plate])))
        bands.append(band)
    for i in range(5):
        for j in range(i):
            common = np.intersect1d(roots[i], roots[j])
            require(len(common) == (9 if i == j+1 else 0), "Unexpected shared web")
    if active is not None:
        require(sum(plate_counts) == int(active.sum()), "Nail field outside digits")
    return dict(shared_vertices_per_adjacent_pair=9, plate_source=source,
                plate_islands=5 if active is not None else None,
                plate_threshold=.5 if active is not None else None, digits=bands)


def triangle_validation(g, cur):
    q, f = g["q"], cur.get("f", g["f"])
    require(f.shape == (2 * len(q), 3), "Triangle count changed")
    pair = f.reshape(-1, 2, 3)
    matches = pair[:, :, :, None] == q[:, None, None, :]
    require(matches.any(axis=3).all(), "Triangle references an unrelated quad")
    idx = matches.argmax(axis=3)
    # (a,b,c) and (a,c,d) may each rotate cyclically, but not reverse or jump.
    steps = (np.roll(idx, -1, axis=2) - idx) % 4
    require(np.all(np.sort(steps, axis=2) == [1, 1, 2]), "Reversed or degenerate triangle")
    opp = idx[steps == 2].reshape(-1, 2)
    require(np.all((opp[:, 1] - opp[:, 0]) % 4 == 2), "Triangle pair is not complementary")
    p = cur["v"][f].astype("f8")
    norm = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
    area = np.linalg.norm(norm, axis=1) * .5
    require(area.min() > 1.e-15, "Zero or near-zero surface area")
    detail = dict(triangle_source="input" if "f" in cur else "E02",
                  triangles=len(f), min_area_BU2=float(area.min()),
                  identical_to_E02_triangles=bool(np.array_equal(f, g["f"])),
                  changed_diagonals=int((opp[:, 0] % 2).sum()))
    if "vn" in cur:
        vn = cur["vn"].astype(float)
        require(vn.shape == cur["v"].shape and np.isfinite(vn).all(), "Invalid vertex normals")
        d = np.abs(np.linalg.norm(vn, axis=1) - 1)
        envelope = dot(unit(norm)[:, None, :], vn[f])
        require(d.max() < 1.e-4 and np.all(envelope > 0), "Vertex normal conflict")
        detail.update(vertex_normal_max_norm_error=float(d.max()), min_face_vertex_normal_dot=float(envelope.min()))
    return detail


def quad_data(v, q):
    pts = v[q]
    e = np.roll(pts, -1, axis=1) - pts
    h = np.roll(e, -1, axis=1)
    nt = np.cross(e, h)
    area = np.linalg.norm(nt, axis=2)
    require(area.min() > 2.e-15, "Collapsed alternate diagonal")
    n = unit(nt.sum(axis=1))
    t = nt / area[:, :, None]
    require(np.all(dot(t, n[:, None]) > 0), "Inverted quad corner")
    return t, n, area, (dot(e, e), dot(h, h), dot(e, h))


def local_shape(g, old, new, neighbors, central, rings):
    q = g["q"]
    t0, n0, a0, (x0, y0, h0) = quad_data(old, q)
    t, n, a, (x, y, h) = quad_data(new, q)
    # The tangent stretch factors on every corner triangle are square roots
    # of the two generalized eigenvalues for G_current / G_original.
    tr = (x * y0 + y * x0 - 2 * h * h0) / a0**2
    ratio = a / a0
    large = np.sqrt(.5 * (tr + np.sqrt(np.maximum(tr**2 - 4 * ratio**2, 0))))
    small = ratio / large
    tilt = angle(t, t0)
    require(tilt.max() < 90, "Orientation reversal relative to E02")
    warp = angle(t[:, :2], t[:, 2:]).max(axis=1)
    low = small.min(axis=1)
    high = large.max(axis=1)
    anis = (large / small).max(axis=1)
    alpha = angle(n[neighbors[:, 0]], n[neighbors[:, 1]])
    alpha0 = angle(n0[neighbors[:, 0]], n0[neighbors[:, 1]])
    ctr = new[q].mean(axis=1)
    mids = new[central].mean(axis=1)
    rows = rings[q].min(axis=1)
    bands = {
        "upper_fixed": (0, 18), "calf_blend": (18, 48), "ankle": (48, 80), "heel_instep": (80, 123),
        "metatarsals": (123, 152), "toe_webs": (152, 165), "distal_toes": (165, 205)}
    detail = {}
    for band, (a1, a2) in bands.items():
        sel = (rows >= a1) & (rows < a2)
        wedge = sel[neighbors].all(axis=1)
        i = np.flatnonzero(sel)[np.argmax(anis[sel])]
        k = np.flatnonzero(wedge)[np.argmax(alpha[wedge])]
        detail[band] = dict(rows=[a1, a2 - 1], quads=int(sel.sum()),
                            tangent_min_factor=float(low[sel].min()),
                            tangent_max_factor=float(high[sel].max()),
                            tangent_anisotropy_p99=float(np.percentile(anis[sel], 99)),
                            tangent_anisotropy_max=float(anis[i]),
                            anisotropy_peak_local_BU=ctr[i].tolist(),
                            anisotropy_peak_vertex_ids=g["ids"][q[i]].tolist(),
                            warp_deg_max=float(warp[sel].max()),
                            old_hinge_deg_max=float(alpha0[wedge].max()),
                            hinge_deg_p99=float(np.percentile(alpha[wedge], 99)),
                            hinge_deg_max=float(alpha[k]),
                            max_hinge_local_BU=mids[k].tolist(),
                            max_hinge_edge_ids=g["ids"][central[k]].tolist())
    return dict(all_four_corners=len(q) * 4, alternate_flip_count=int((tilt >= 90).sum()),
                min_alt_triangle_area_BU2=float(a.min() / 2),
                max_rotation_vs_E02_deg=float(tilt.max()), max_warp_deg=float(warp.max()),
                max_hinge_deg=float(alpha.max()), min_area_ratio=float(ratio.min()),
                max_area_ratio=float(ratio.max()), regions=detail)


def sections(cur, f):
    """Exact intersections of all triangles with horizontal planes. No raster or fit."""
    v = cur
    # Keep each undirected edge's unique ID so a shared point is a shared graph vertex.
    directed = np.c_[f.ravel(), np.roll(f, -1, axis=1).ravel()]
    ends, inv = np.unique(np.sort(directed, axis=1), axis=0, return_inverse=True)
    tri_edges = inv.reshape(-1, 3)
    pz = v[ends, 2]
    z0, z1 = pz.min(1), pz.max(1)
    lo, hi = v[f, 2].min(1), v[f, 2].max(1)
    spans = []
    for h in np.arange(35, 281, dtype=float) / 1000:
        hit = (z0 < h) & (h <= z1)
        ids = np.flatnonzero(hit)
        e = tri_edges[(lo < h) & (h <= hi)]
        edges = e[hit[e]].reshape(-1, 2)
        require(cycles(edges, len(ids)) == 1, f"Unexpected cross-section at {h:g} BU")
        p, q = v[ends[ids, 0]], v[ends[ids, 1]]
        u = p + (q - p) * ((h - p[:, 2]) / (q[:, 2] - p[:, 2]))[:, None]
        l, r = u[:, :2].min(0), u[:, :2].max(0)
        spans.append([h, *((l + r) / 2), *(r - l)])
    return np.array(spans)


def compare_sections(g, cur, old, new):
    before = sections(old, g["f"])
    f = cur.get("f", g["f"])
    after = sections(new, f)
    d = after[:, 1:3] - before[:, 1:3]
    move = np.linalg.norm(d, axis=1)
    z = after[:, 0]
    j = np.argmax(move)
    width = np.where((z >= .05) & (z <= .105), after[:, 4], np.inf)
    m = np.argmin(width)
    indices = np.where(np.isin(np.rint(z * 1000), [35, 40, 50, 60, 70, 80, 90, 100, 120, 140, 160, 180, 190, 210, 230, 250, 265, 280]))[0]
    return dict(single_closed_loop_planes_each=len(after),
                local_z_range_BU=[float(z.min()), float(z.max())], step_BU=.001,
                max_centroid_box_shift_BU=float(move[j]), max_shift_local_z_BU=float(z[j]),
                narrowest_ankle_width_BU=float(width[m]), narrowest_ankle_local_z_BU=float(z[m]),
                columns="height,cx0,cy0,depth0,width0,cx,cy,depth,width",
                sampled_BU=np.c_[before, after[:, 1:]][indices].round(9).tolist())


def canonical(q):
    ix = (q.argmin(1)[:, None] + np.arange(4)) % 4
    rolled = np.take_along_axis(q, ix, axis=1)
    return rolled[np.lexsort(rolled.T)]


def bilateral(base, current):
    require(not len(np.intersect1d(base["L"]["ids"], base["R"]["ids"])), "Overlapping patch IDs")
    left, right = [local(base[s]["v"], s) for s in "LR"]
    left2, right2 = [local(current[s]["v"], s) for s in "LR"]
    d, link = cKDTree(left).query(right)
    require(len(np.unique(link)) == len(right) and d.max() < .00008, "Invalid E02 pairing")
    require(np.array_equal(canonical(base["L"]["q"]), canonical(link[base["R"]["q"]][:, ::-1])),
            "The mirror relation does not preserve opposite oriented quads")
    err = np.linalg.norm((left2 - left)[link] - (right2 - right), axis=1)
    require(err.max() < 2.e-7, "Asymmetric edit relative to original stance")
    distal = right[:, 2] <= .1
    mirror_abs = np.linalg.norm(left2[link] - right2, axis=1)
    out = dict(vertex_bijection=len(link), opposite_winding_quads=len(base["L"]["q"]),
               max_original_local_position_error_BU=float(d.max()),
               max_mirrored_edit_error_BU=float(err.max()),
               max_local_position_error_BU=float(mirror_abs.max()),
               max_distal_local_position_error_BU=float(mirror_abs[distal].max()),
               distal_limit_local_z_BU=.1,
               max_world_y_pair_bias_BU=float(abs(current["L"]["v"][link, 1] + current["R"]["v"][:, 1])[distal].max()))
    for key in ("nail", "uvw"):
        require((key in current["L"]) == (key in current["R"]), f"Missing {key} on one side")
        if key in current["L"]:
            nail = np.abs(current["L"][key][link] - current["R"][key])
            require(nail.max() < 1.e-5, f"{key} attributes do not match across corresponding toes")
            out[key + "_max_abs_error"] = float(nail.max())
    return out


def audit_side(side, g, cur, expected, strict):
    if strict:
        require(all(x in cur for x in ("q", "ids", "f", "v", "vn", "parent", "faces")),
                "Missing reopened geometry")
        require(all(x in cur for x in ("Basis", "half", "rod")), "Missing reopened shape keys")
        require("uvw" in cur or "nail" in cur, "Missing reopened plate data")
    for key in ("ids", "q", "parent", "faces"):
        if key in cur:
            require(np.array_equal(cur[key], g[key]), f"Modified {key} sequence")
    require(cur["v"].shape == g["v"].shape and np.isfinite(cur["v"]).all(), "Bad coordinates")
    for key in ("nail", "uvw"):
        if key in cur:
            nail = cur[key]
            require(nail.shape == g["v"].shape and np.isfinite(nail).all(), f"Malformed {key} data")
    checks = []
    if expected:
        checks = ["v", *[key for key in ("nail", "uvw") if key in cur]]
        for key in checks:
            require(np.array_equal(expected[key], cur[key]), f"Readback changed {key}")
        if strict:
            require({"uvw", "nail"}.issubset(checks), "Missing F01 material input")
    old, new = local(g["v"], side), local(cur["v"], side)
    key_checks = {}
    for key in ("Basis", "basis", "half", "rod"):
        if key in cur:
            require(np.array_equal(cur[key], cur["v"]), f"Local {key} diverges from the static mesh")
            key_checks[key] = len(new)
    report, edges, adjacent, common, rows = topology(g["q"], len(new), old, new)
    checked = ["v", "q", "f", "ids", "vn", "nail", "uvw", "Basis", "half", "rod"]
    hashes = {k: sha256(np.ascontiguousarray(cur[k])).hexdigest() for k in checked if k in cur}
    return dict(original=g["path"], original_sha256=g["sha256"],
                sample=cur["path"], sample_sha256=cur["sha256"],
                array_sha256=hashes,
                compared_input_sha256=(expected["sha256"] if expected else None),
                preserved_E02_arrays=[k for k in ("ids", "q", "parent", "faces") if k in cur],
                compared_input=(expected["path"] if expected else None), matched_arrays=checks,
                topology=report, triangles=triangle_validation(g, cur),
                verified_local_key_coordinates=key_checks, toes=toes(g, cur, new, edges),
                surface=local_shape(g, old, new, adjacent, common, rows),
                sections=compare_sections(g, cur, old, new))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prefix", default="work/fit", help="Relative stem before L.npz and R.npz")
    parser.add_argument("--name", default="fit")
    parser.add_argument("--expected", help="Exact source for checking reopened v and nail arrays")
    parser.add_argument("--strict-reopen", action="store_true")
    opts = parser.parse_args()
    require(re.fullmatch(r"[A-Za-z0-9_-]+", opts.name), "Invalid output name")
    base = {s: load("work/", s) for s in "LR"}
    current = {s: load(opts.prefix, s) for s in "LR"}
    result = {"mode": "reopened patch" if opts.strict_reopen else "local candidate",
              "scope": "Static quad flow and corner distortion only. No skinning, pose or collision claim.",
              "local_axes": "x forward, y lateral, z upward. yL=Y-.0667, yR=-Y-.0674, z=Z-.018. BU."}
    for side in "LR":
        expected = load(opts.expected, side) if opts.expected else None
        result[side] = audit_side(side, base[side], current[side], expected, opts.strict_reopen)
    result["bilateral"] = bilateral(base, current)
    out = HERE / (opts.name + ".json")
    out.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    print(out.name, result["L"]["topology"])
    print(result["bilateral"])


if __name__ == "__main__":
    main()
