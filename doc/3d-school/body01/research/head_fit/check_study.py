"""Run inside Blender 5.3 with the body01 A/B study copy open, never the head master."""

import hashlib
import json
from pathlib import Path

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree


HERE = Path(__file__).resolve().parent
SOURCE = Path(bpy.data.filepath).resolve()
assert HERE.parents[1] in SOURCE.parents and SOURCE.suffix == ".blend"
assert len(bpy.data.scenes) == 2
assert all(s.name.startswith(("Study A", "Study B")) for s in bpy.data.scenes)
CUT = 0.355
RADIUS = 0.030
LIMIT = 4000


def xyz(mesh):
    data = np.empty(3 * len(mesh.vertices), np.float32)
    mesh.vertices.foreach_get("co", data)
    return data.reshape(-1, 3)


def triangles(mesh):
    if len(mesh.loops) == 3 * len(mesh.polygons):
        data = np.empty(len(mesh.loops), np.int32)
        mesh.loops.foreach_get("vertex_index", data)
    else:
        mesh.calc_loop_triangles()
        data = np.empty(3 * len(mesh.loop_triangles), np.int32)
        mesh.loop_triangles.foreach_get("vertices", data)
    return data.reshape(-1, 3)


def bbox(p):
    return np.array([p.min(axis=0), p.max(axis=0)])


def within(p, bounds, pad):
    return ((p >= bounds[0] - pad) & (p <= bounds[1] + pad)).all(axis=1)


def box_distance(a, b):
    return float(np.linalg.norm(np.maximum(0, np.maximum(a[0] - b[1], b[0] - a[1]))))


class Surface:
    def __init__(self, name, points, faces):
        self.name = name
        ids, local = np.unique(faces.ravel(), return_inverse=True)
        self.p = points[ids]
        f = local.reshape(-1, 3)
        a, b, c = self.p[f[:, 0]], self.p[f[:, 1]], self.p[f[:, 2]]
        area = np.cross(b - a, c - a)
        valid = (area * area).sum(axis=1) > 1e-24
        self.f = f[valid]
        self.b = bbox(self.p)
        self._tree = None

    @property
    def tree(self):
        if self._tree is None:
            self._tree = BVHTree.FromPolygons(self.p.tolist(), self.f.tolist(), all_triangles=True)
        return self._tree


def proxy_parts(scene, deps, head):
    parts = []
    for obj in scene.objects:
        if obj.type not in {"MESH", "CURVE", "SURFACE", "FONT"} or obj.original == head.original:
            continue
        evaluated = obj.evaluated_get(deps)
        mesh = evaluated.to_mesh()
        try:
            if not mesh or not len(mesh.polygons):
                continue
            matrix = np.array(evaluated.matrix_world, np.float32)
            points = xyz(mesh) @ matrix[:3, :3].T + matrix[:3, 3]
            if points[:, 2].max() < -RADIUS:
                continue
            faces = triangles(mesh)
            faces = faces[(points[:, 2][faces] >= -RADIUS).any(axis=1)]
            if len(faces):
                parts.append(Surface(obj.name, points, faces))
        finally:
            evaluated.to_mesh_clear()
    assert sum("Throat" in part.name for part in parts) == 1
    return parts


def hair_mask(head, ids):
    mesh = head.data
    assert len(mesh.loops) == 3 * len(mesh.polygons)
    tex = next(n.image for n in mesh.materials[0].node_tree.nodes
               if n.type == "TEX_IMAGE" and "regions" in n.label)
    assert tex.packed_file
    uv = np.empty(len(mesh.loops) * 2, np.float32)
    mesh.uv_layers.active.data.foreach_get("uv", uv)
    centers = uv.reshape(-1, 3, 2)[ids].mean(axis=1)
    del uv
    w, h = tex.size
    indices = ((centers % 1) * [w, h]).astype(np.int32)
    rgba = np.empty(4 * w * h, np.float32)
    tex.pixels.foreach_get(rgba)
    return rgba.reshape(h, w, 4)[indices[:, 1], indices[:, 0], 0] >= .5


def split_head(head, parts):
    matrix = np.array(head.matrix_world, np.float32)
    assert np.allclose(matrix[:3, :3], np.eye(3))
    assert np.allclose(matrix[:3, 3], [0, .000244140625, 0], atol=1e-6)
    p = xyz(head.data) + matrix[:3, 3]
    f = triangles(head.data)
    assert len(f) == 4823456 and len(p) == 2477769
    z = p[:, 2]
    facial = (p[:, 0] > .155) & (abs(p[:, 1] - matrix[1, 3]) < .050)
    chin = float(z[facial].min())
    height = float(z.max() - chin)
    assert abs(height - .60775676) < 1e-6 and abs(z.min()) < 1e-6
    lower = (z[f] <= CUT).any(axis=1)
    low = f[lower]
    right = p[:, 1][low].mean(axis=1) < matrix[1, 3]
    regions = [Surface("lock_R", p, low[right]), Surface("lock_L", p, low[~right])]
    # Upper head cannot hit anything outside this box. Include crossing faces.
    boxes = [part.b for part in parts if part.b[1, 2] >= CUT - RADIUS]
    bounds = bbox(np.vstack(boxes))
    candidates = ~lower & (z[f] <= bounds[1, 2] + RADIUS).any(axis=1)
    ids = np.flatnonzero(candidates)
    for axis in (0, 1):
        dim = p[:, axis][f[ids]]
        ids = ids[(dim.min(axis=1) <= bounds[1, axis] + RADIUS) &
                  (dim.max(axis=1) >= bounds[0, axis] - RADIUS)]
    mask = hair_mask(head, ids)
    regions += [Surface("upper_hair", p, f[ids[mask]]),
                Surface("jaw", p, f[ids[~mask]])]
    return regions, height, chin


def samples(surface, opposing):
    points = surface.p[within(surface.p, opposing.b, RADIUS)]
    if len(points) > LIMIT:
        return points[np.linspace(0, len(points)-1, LIMIT).astype(np.int32)]
    if len(surface.f) < LIMIT:
        centroids = surface.p[surface.f].mean(axis=1)
        points = np.vstack([points, centroids[within(centroids, opposing.b, RADIUS)]])
    return points


def distance(region, part):
    # Deterministic bidirectional sample, with dense local refinement.
    best, pair, checked = RADIUS, None, 0
    for refine in (False, True):
        for side, (a, b) in enumerate(((region, part), (part, region))):
            if refine:
                target = np.array(pair[side])
                points = a.p[(np.abs(a.p - target) < .010).all(axis=1)]
            else:
                points = samples(a, b)
            checked += len(points)
            for v in points.tolist():
                hit, _, _, d = b.tree.find_nearest(v, best)
                if hit is not None and d < best:
                    best = d
                    pair = [list(hit), v] if side else [v, list(hit)]
        if pair is None:
            break
    return (best if pair else None), pair, checked


def inspect_pair(region, part, height, chin):
    throat = "Throat" in part.name
    item = dict(region=region.name, part=part.name,
                intended_jaw_join=(throat and region.name == "jaw"))
    hits = region.tree.overlap(part.tree)
    item["overlap_pairs"] = len(hits)
    if hits:
        ia, ib = np.array(hits, np.int32).T
        tagged = region.p[region.f[np.unique(ia)]].reshape(-1, 3)
        box = bbox(tagged)
        item.update(contact_head_triangle_bbox_BU=box.tolist(),
                    below_chin_range_H=[(chin - float(zz)) / height for zz in box[::-1, 2]],
                    unique_head_triangles=len(np.unique(ia)),
                    unique_proxy_triangles=len(np.unique(ib)))
        if region.name.startswith("lock"):
            # Removal estimate along -X, sampled at head vertices near the contact.
            dx = []
            for x, y, z in region.p[within(region.p, box, .015)].tolist():
                q = part.tree.ray_cast((.50, y, z), (-1, 0, 0))[0]
                if q is not None and q.x > x:
                    dx.append(q.x - x)
            if dx:
                item["sampled_push_back_X_H"] = max(dx) / height
    else:
        dist, pair, count = distance(region, part)
        item.update(gap_sample_BU=dist, gap_sample_H=dist / height if dist is not None else None,
                    nearest_head_proxy_BU=pair, samples=count)
    return item


def survey(scene):
    bpy.context.window.scene = scene
    deps = bpy.context.evaluated_depsgraph_get()
    assert deps.scene_eval.original == scene
    head, = [obj.evaluated_get(deps) for obj in scene.objects
             if obj.type == "MESH" and "D02" in obj.name]
    parts = proxy_parts(scene, deps, head)
    regions, height, chin = split_head(head, parts)
    tested = [inspect_pair(region, part, height, chin)
              for region in regions for part in parts if box_distance(region.b, part.b) <= RADIUS]
    print(scene.name, "pairs checked", len(tested), flush=True)
    for item in tested:
        if item["overlap_pairs"] or item.get("gap_sample_H") is not None:
            print(item["region"], item["part"], item["overlap_pairs"],
                  item.get("gap_sample_H"), item.get("sampled_push_back_X_H"),
                  item.get("below_chin_range_H"), flush=True)
    return dict(scene=scene.name, head=head.name, height_BU=height, chin_z_BU=chin,
                proxy_parts_in_z_range=[p.name for p in parts],
                region_triangles={r.name:len(r.f) for r in regions}, pairs=tested)


if __name__ == "__main__":
    with SOURCE.open("rb") as handle:
        sha = hashlib.file_digest(handle, "sha256").hexdigest()
    report = dict(study=SOURCE.name, sha256=sha, blender=bpy.app.version_string, cut_z_BU=CUT,
                  probe_radius_BU=RADIUS, scenes=[survey(scene) for scene in bpy.data.scenes])
    outfile = HERE / (SOURCE.stem + "_qa.json")
    outfile.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(outfile)
