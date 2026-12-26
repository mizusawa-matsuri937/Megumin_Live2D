"""Local checks only. Blender -b --factory-startup --python finger_check.py.
Optional color-path sensitivity check: python3 finger_check.py --color (Pillow, NumPy).
No blend/GLB importer, scene edits, renders or writes. C01 only.
"""
from pathlib import Path
from itertools import combinations
import io
import json
import struct
import sys
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
REPORT = json.loads((ROOT / "records/geometry.json").read_text())
INPUT = ROOT / "compatible/C01_blender.glb"
HEIGHT = REPORT["hand_cuff_probe"]["height_BU"]


def mapped_arrays():
    with INPUT.open("rb") as stream:
        stream.seek(12)
        length, kind = struct.unpack("<I4s", stream.read(8))
        assert kind == b"JSON"
        doc = json.loads(stream.read(length))
        assert stream.read(8)[4:] == b"BIN\0"
        start = stream.tell()
    node, = doc["nodes"]
    prim, = doc["meshes"][node["mesh"]]["primitives"]
    assert not {"matrix", "scale", "rotation"}.intersection(node)
    assert prim.get("mode", 4) == 4

    def mapped(index, datatype, size, dtype):
        acc = doc["accessors"][index]
        buf = doc["bufferViews"][acc["bufferView"]]
        assert acc["componentType"] == datatype and buf.get("byteStride", 4*size) == 4*size
        offset = start + buf.get("byteOffset", 0) + acc.get("byteOffset", 0)
        return np.memmap(INPUT, dtype=dtype, mode="r", offset=offset, shape=(acc["count"],size))

    positions = mapped(prim["attributes"]["POSITION"], 5126, 3, "<f4")
    faces = mapped(prim["indices"], 5125, 1, "<u4").reshape(-1,3)
    color = None
    if "--color" in sys.argv:
        from PIL import Image
        index = doc["materials"][prim["material"]]["pbrMetallicRoughness"]["baseColorTexture"]["index"]
        source = doc["images"][doc["textures"][index]["source"]]
        view = doc["bufferViews"][source["bufferView"]]
        with INPUT.open("rb") as stream:
            stream.seek(start + view["byteOffset"])
            image = Image.open(io.BytesIO(stream.read(view["byteLength"])))
        color = mapped(prim["attributes"]["TEXCOORD_0"], 5126, 2, "<f4"), image
    return positions, faces, np.asarray(node["translation"]), color


def hand_slice(points, faces, translation, color, sign):
    """Read only positions + indices for crop. Keep every face touching a selected vertex."""
    # Convert glTF XYZ to Blender X,-Z,Y.
    anchor = REPORT["hand_cuff_probe"]["+Y" if sign > 0 else "-Y"]
    tip = np.asarray(anchor["tip_BU"])
    u, d, z = anchor["axis_outward_depth_down"]
    direction = np.array([d, sign*u, -z])
    mask = ((-sign*(points[:,2] + translation[2]) > .170) &
            (points[:,1] > .48) & (points[:,1] < .645) &
            (points[:,0] > .020))
    ids = np.flatnonzero(mask)
    def convert(ids):
        return (points[ids] + translation)[:,[0,2,1]] * [1,-1,1]
    frac = (tip - convert(ids)) @ direction / HEIGHT
    mask[ids[(frac < -.015) | (frac > .078)]] = False
    chunks = []
    for i in range(0, len(faces), 200000):
        tri = faces[i:i+200000]
        chunks.append(tri[mask[tri].any(axis=1)])
    old, inverse = np.unique(np.concatenate(chunks).ravel(), return_inverse=True)
    # Exact positions only: join duplicate records on UV seams, no tolerance welding.
    local, weld = np.unique(convert(old), axis=0, return_inverse=True)
    tri = weld.ravel()[inverse].reshape(-1,3)
    tri = tri[(tri[:,0]!=tri[:,1]) & (tri[:,1]!=tri[:,2]) & (tri[:,2]!=tri[:,0])]
    red = None
    if color is not None:
        uv, image = color
        samples = np.floor((uv[old] % 1.) * image.size).astype(int)
        value = [image.getpixel(tuple(v))[0] for v in samples]
        red = np.full(len(local), 255, np.uint8)
        np.minimum.at(red, weld.ravel(), value)
    return local, tri, (tip-local) @ direction / HEIGHT, red


def surface_contacts(verts, tri, s, threshold, component, ids):
    """Use a conservative superset, including triangles straddling the station plane."""
    from mathutils.bvhtree import BVHTree
    touched = (s[tri] <= threshold)
    t = tri[touched.any(axis=1)]
    active = touched[touched.any(axis=1)].argmax(axis=1)
    roots = component[t[np.arange(len(t)), active]]
    trees = []
    for key in ids:
        local = t[roots == key]
        indices, inverse = np.unique(local.ravel(), return_inverse=True)
        points = verts[indices]
        clipped = verts[indices[s[indices] <= threshold]]
        tree = BVHTree.FromPolygons(points.tolist(), inverse.reshape(-1,3).tolist(), all_triangles=True)
        trees.append((tree, clipped))
        print(" component", len(indices), len(local), "center", clipped.mean(axis=0).round(5),
              "bounds", clipped.min(axis=0).round(5), clipped.max(axis=0).round(5))
    contacts, distances = 0, []
    for (i,(a,x)), (j,(b,y)) in combinations(enumerate(trees), 2):
        pairs = a.overlap(b)
        contacts += len(pairs)
        nearest = min(min(tree.find_nearest(v)[3] for v in points.tolist())
                      for tree, points in ((a,y), (b,x)))
        distances.append(nearest)
        print(" pair", i, j, "contacts", len(pairs), "vertex/surface sample BU", round(nearest,7))
    print(" overlap total", contacts, "minimum sample", min(distances, default=None))


def scan(verts, tri, s, stations, red=None, cut=0):
    # A linear scalar over each triangle gives sublevel connectivity via its active edges.
    edges = np.concatenate([tri[:,[0,1]],tri[:,[1,2]],tri[:,[2,0]]])
    edges = np.unique(np.sort(edges,axis=1),axis=0)
    if red is not None:
        edges = edges[red[edges].min(axis=1) >= cut]
    levels = s[edges].max(axis=1)
    order = np.argsort(levels)
    parent = list(range(len(verts)))
    sizes = [1] * len(parent)
    birth = s.tolist()
    def root(i):
        while parent[i]!=i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    step = 0
    for threshold in stations:
        while step < len(order) and levels[order[step]] <= threshold:
            k = order[step]
            step += 1
            a, b = [root(int(x)) for x in edges[k]]
            if a == b:
                continue
            if (birth[a],a) > (birth[b],b):
                a,b = b,a
            if min(sizes[a],sizes[b]) > 500 and levels[k] - birth[b] > .002:
                print(" merge", round(float(levels[k]),7), "births", round(birth[a],7),
                      round(birth[b],7), "sizes", sizes[a], sizes[b],
                      "position", verts[edges[k][s[edges[k]].argmax()]].round(6))
            parent[b] = a
            sizes[a] += sizes[b]
        if red is not None:
            continue
        component = np.array([root(i) for i in range(len(verts))])
        ids, counts = np.unique(component[s <= threshold], return_counts=True)
        print(" station", threshold, "component sizes", counts.tolist())
        if threshold in (.030, .060):
            surface_contacts(verts, tri, s, threshold, component, ids[counts>=50])


if __name__ == "__main__":
    mapped = mapped_arrays()
    for sign in (-1, 1):
        print("Side", sign)
        p, f, s, red = hand_slice(*mapped, sign)
        print(len(p), len(f), s.min(), s.max())
        if red is None:
            scan(p, f, s, [.030, .043, .060, .066])
        else:
            for cutoff in (0, 115, 145, 175, 200):
                print("red threshold", cutoff)
                scan(p, f, s, [.066], red, cutoff)

