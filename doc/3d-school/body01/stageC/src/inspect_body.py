"""Read-only GLB inventory and local hand/cuff sections for Blender 5.3.

blender -b --factory-startup -noaudio --disable-autoexec --python-exit-code 1 \
  -P inspect_body.py -- body.glb report.json
"""

import base64
import hashlib
import json
from pathlib import Path
import struct
import sys

import bpy
import numpy as np


def header_size(buf):
    """Native resolution, read from the container without decoding the texture."""
    if len(buf) < 32:
        return None, None
    if buf.startswith(b"\x89PNG\r\n\x1a\n"):
        return "PNG", struct.unpack_from(">II", buf, 16)
    if buf.startswith(b"\xabKTX 20\xbb\r\n\x1a\n"):
        return "KTX2", struct.unpack_from("<II", buf, 20)
    if buf[:4] == b"RIFF" and buf[8:12] == b"WEBP":
        def le(offset, length):
            return int.from_bytes(buf[offset:offset + length], "little")
        if buf[12:16] == b"VP8X":
            return "WEBP", [le(24, 3) + 1, le(27, 3) + 1]
        if buf[12:16] == b"VP8L":
            return "WEBP", [(le(21, 4) & 16383) + 1, ((le(21, 4) >> 14) & 16383) + 1]
        if buf[12:16] == b"VP8 ":
            return "WEBP", [le(26, 2) & 16383, le(28, 2) & 16383]
        return "WEBP", None
    if buf[:2] == b"\xff\xd8":
        i = 2
        while i + 9 < len(buf):
            if buf[i] != 255 or buf[i + 1] == 255:
                i += 1
                continue
            mark = buf[i + 1]
            if mark in (0xda, 0xd9):
                break
            if mark in (0xc0, 0xc1, 0xc2, 0xc3, 0xc5, 0xc6, 0xc7,
                        0xc9, 0xca, 0xcb, 0xcd, 0xce, 0xcf):
                h, w = struct.unpack_from(">HH", buf, i + 5)
                return "JPEG", [w, h]
            i += 2 + struct.unpack_from(">H", buf, i + 2)[0]
        return "JPEG", None
    return None, None


def texture_slots(mapping, prefix=""):
    for key, value in mapping.items():
        if not isinstance(value, dict):
            continue
        role = prefix + key
        if key.endswith("Texture") and "index" in value:
            yield role, value["index"]
        else:
            yield from texture_slots(value, role + ".")


def inventory(source):
    size = source.stat().st_size
    with source.open("rb") as stream:
        sha = hashlib.file_digest(stream, "sha256").hexdigest()
        stream.seek(0)
        magic, version, length = struct.unpack("<4sII", stream.read(12))
        if (magic, version, length) != (b"glTF", 2, size):
            raise ValueError("Not a complete glTF 2.0 binary")
        n, kind = struct.unpack("<I4s", stream.read(8))
        if kind != b"JSON" or n > length - 20:
            raise ValueError("Missing GLB JSON chunk")
        gltf = json.loads(stream.read(n))
        for ref in gltf.get("buffers", []) + gltf.get("images", []):
            if "uri" in ref and not ref["uri"].startswith("data:"):
                raise ValueError("External GLB resources are not read by this offline inspector")
        binary_offset = None
        while stream.tell() + 8 <= length:
            chunk, kind = struct.unpack("<I4s", stream.read(8))
            if stream.tell() + chunk > length:
                raise ValueError("Incomplete GLB chunk")
            if kind == b"BIN\x00":
                binary_offset = stream.tell()
                break
            stream.seek(chunk, 1)
        images = []
        for i, image in enumerate(gltf.get("images", [])):
            prefix, byte_count = b"", None
            if "bufferView" in image:
                view = gltf["bufferViews"][image["bufferView"]]
                byte_count = view["byteLength"]
                if view.get("buffer", 0) == 0 and binary_offset is not None:
                    stream.seek(binary_offset + view.get("byteOffset", 0))
                    prefix = stream.read(min(262144, byte_count))
            elif "uri" in image:
                uri = image["uri"]
                offset = uri.index(",") + 1
                if ";base64" in uri[:offset]:
                    prefix = base64.b64decode(uri[offset:offset + 262144])
            fmt, dimensions = header_size(prefix)
            images.append(dict(index=i, mime=image.get("mimeType"), format=fmt,
                               size_px=dimensions, encoded_bytes=byte_count, roles=[]))
    materials = []
    for i, mat in enumerate(gltf.get("materials", [])):
        slots = []
        for role, texture_id in texture_slots(mat):
            texture = gltf["textures"][texture_id]
            sources = [texture] + list(texture.get("extensions", {}).values())
            for entry in sources:
                if "source" not in entry:
                    continue
                source_id = entry["source"]
                images[source_id]["roles"].append(role)
                slots.append(dict(role=role, texture=texture_id, image=source_id))
        materials.append(dict(index=i, name=mat.get("name"), slots=slots,
                              double_sided=mat.get("doubleSided", False),
                              alpha_mode=mat.get("alphaMode", "OPAQUE")))
    meshes = []
    for i, mesh in enumerate(gltf.get("meshes", [])):
        primitives = []
        for prim in mesh["primitives"]:
            pos = gltf["accessors"][prim["attributes"]["POSITION"]]
            mode = prim.get("mode", 4)
            count = gltf["accessors"][prim["indices"]]["count"] if "indices" in prim else pos["count"]
            total = count // 3 if mode == 4 else max(count - 2, 0) if mode in (5, 6) else 0
            primitives.append(dict(mode=mode, vertex_records=pos["count"], indexed="indices" in prim,
                                   element_count=count, triangles=total, material=prim.get("material"),
                                   attributes=list(prim["attributes"])))
        meshes.append(dict(index=i, primitives=primitives, triangles=sum(q["triangles"] for q in primitives)))
    scene_id = gltf.get("scene", 0)
    nodes = gltf.get("nodes", [])
    instances = []
    def visit(index, parents):
        if index in parents:
            raise ValueError("Cycle in GLB node hierarchy")
        node = nodes[index]
        if "mesh" in node:
            ext = node.get("extensions", {}).get("EXT_mesh_gpu_instancing", {})
            accessors = list(ext.get("attributes", {}).values())
            copies = gltf["accessors"][accessors[0]]["count"] if accessors else 1
            instances.append((node["mesh"], copies))
        for child in node.get("children", []):
            visit(child, parents | {index})
    if gltf.get("scenes"):
        for index in gltf["scenes"][scene_id].get("nodes", []):
            visit(index, set())
    return dict(file=source.name, sha256=sha, bytes=size, version=version, default_scene=scene_id,
                extensions=gltf.get("extensionsUsed", []), meshes=meshes, materials=materials,
                images=images, triangles_definitions=sum(m["triangles"] for m in meshes),
                triangles_default_scene=sum(meshes[i]["triangles"] * n for i, n in instances))


def array(collection, prop, cols, dtype):
    result = np.empty((len(collection), cols), dtype)
    collection.foreach_get(prop, result.ravel())
    return result


def world_points(obj):
    pts = array(obj.data.vertices, "co", 3, np.float32)
    matrix = np.array(obj.matrix_world, np.float32)
    for start in range(0, len(pts), 100000):
        chunk = pts[start:start+100000]
        chunk[:] = chunk @ matrix[:3, :3].T + matrix[:3, 3]
        if not np.isfinite(chunk).all():
            raise ValueError("Non-finite vertex coordinates")
    return pts


def face_indices(mesh):
    if len(mesh.polygons) * 3 == len(mesh.loops):
        return array(mesh.loops, "vertex_index", 1, np.int32).reshape(-1, 3)
    mesh.calc_loop_triangles()
    return array(mesh.loop_triangles, "vertices", 3, np.int32)


def mesh_record(obj):
    mesh = obj.data
    loops = array(mesh.loops, "edge_index", 1, np.int32).ravel()
    count = np.zeros(len(mesh.edges), np.uint32)
    np.add.at(count, loops, 1)
    edge_counts = dict(loose=int((count == 0).sum()), boundary=int((count == 1).sum()),
                       more_than_two_faces=int((count > 2).sum()))
    del count, loops
    pts = world_points(obj)
    faces = face_indices(mesh)
    surface, zero = 0., 0
    for start in range(0, len(faces), 80000):
        f = pts[faces[start:start+80000]].astype(np.float64)
        cross = np.cross(f[:, 1] - f[:, 0], f[:, 2] - f[:, 0])
        areas = np.linalg.norm(cross, axis=1) / 2
        zero += int((areas == 0.).sum())
        surface += float(areas.sum())
    low, high = pts.min(axis=0), pts.max(axis=0)
    return dict(name=obj.name, vertices=len(pts), triangles=len(faces), polygons=len(mesh.polygons),
                edges=len(mesh.edges), edge_incidence=edge_counts, uv_layers=[uv.name for uv in mesh.uv_layers],
                material_slots=len(obj.material_slots), modifiers=[m.type for m in obj.modifiers],
                zero_area_triangles=zero, area_BU2=surface, min_BU=low.tolist(),
                max_BU=high.tolist(), dimensions_BU=(high - low).tolist())


def candidate_data(objects, low, high, lateral, depth):
    """Discard torso, boots and head opening from the triangle sample before slicing."""
    height = high[2] - low[2]
    mid = .5 * (high + low)
    spans = []
    foot = [[], []]
    for obj in objects:
        points = world_points(obj)
        points -= mid
        points /= height
        points[:, 2] = .5 - points[:, 2]
        if lateral == 1:
            points[:, [0, 1]] = points[:, [1, 0]]
        for bucket, (d0, d1) in zip(foot, ((.94, .99), (.82, .88))):
            band = points[(points[:, 2] >= d0) & (points[:, 2] <= d1)]
            if len(band):
                bucket.append((float(band[:, 1].min()), float(band[:, 1].max())))
        faces = face_indices(obj.data)
        for start in range(0, len(faces), 80000):
            ids = faces[start:start+80000]
            d = points[:, 2][ids]
            u = points[:, 0][ids]
            keep = (d.min(axis=1) < .625) & (d.max(axis=1) > .15) & (abs(u).max(axis=1) > .095)
            if keep.any():
                spans.append(points[ids[keep]])
        del points, faces
    centers = [(.5 * (min(t[0] for t in band) + max(t[1] for t in band))) if band else None for band in foot]
    delta = centers[0] - centers[1] if None not in centers else None
    return (np.concatenate(spans) if spans else None), dict(
        axis="XY"[depth], boot_band_depth_centers=centers, toe_minus_shin=delta,
        note="Depth midpoint shift is only a facing clue. Confirm front and character sides visually.")


def cross_section(triangles, values, low, high, level):
    """Return 3D segments of a plane intersection. Avoid exact vertex-level tangencies."""
    crossing = (low <= level) & (high > level)
    t = triangles[crossing].astype(np.float64)
    v = values[crossing].astype(np.float64)
    if not len(t):
        return []
    above = v > level
    i = np.where(above.sum(axis=1) == 1, above.argmax(axis=1), above.argmin(axis=1))
    j = np.arange(len(i))
    a, h = t[j, i], v[j, i]
    ends = []
    for step in (1, 2):
        k = (i + step) % 3
        w = (level - h) / (v[j, k] - h)
        ends.append(a + (t[j, k] - a) * w[:, None])
    return np.stack(ends, axis=1)


def closed_loops(seg, center, basis):
    """Reconnect colocated UV seam ends on this section only. Never change the mesh."""
    if not len(seg):
        return [], 0
    uv = (seg - center) @ basis
    keys = np.rint(uv / 1.e-5).astype(np.int32)
    graph, edges = {}, {}
    for index, (a, b) in enumerate(keys.tolist()):
        a, b = tuple(a), tuple(b)
        if a == b:
            continue
        graph.setdefault(a, set()).add(b)
        graph.setdefault(b, set()).add(a)
        edges[a] = index, 0
        edges[b] = index, 1
    loops, open_count, seen = [], 0, set()
    for seed in graph:
        if seed in seen:
            continue
        path, pending = [], [seed]
        while pending:
            node = pending.pop()
            if node in seen:
                continue
            seen.add(node)
            path.append(node)
            pending.extend(graph[node] - seen)
        if len(path) < 4:
            continue
        if any(len(graph[n]) != 2 for n in path):
            open_count += 1
            continue
        # For a degree-2 cycle this traversal follows its perimeter.
        r, c = zip(*(edges[n] for n in path))
        p = uv[r, c]
        xyz = seg[r, c]
        if np.linalg.norm(p.mean(axis=0)) > .112:
            continue
        span = float(np.ptp(p, axis=0).max())
        length = float(np.linalg.norm(p - np.roll(p, 1, axis=0), axis=1).sum())
        if length < .006:
            continue
        loops.append(dict(points=p, span=span, length=length,
                          interval=(float(xyz[:, 0].min()), float(xyz[:, 0].max()))))
    return loops, open_count


def contains(loop, point):
    a = loop["points"]
    b = np.roll(a, 1, axis=0)
    cross = (a[:, 1] > point[1]) != (b[:, 1] > point[1])
    a, b = a[cross], b[cross]
    hits = a[:, 0] + (b[:, 0]-a[:, 0]) * (point[1]-a[:, 1]) / (b[:, 1]-a[:, 1])
    return bool(np.count_nonzero(hits > point[0]) % 2)


def section_record(seg, center, basis, offset):
    loops, open_count = closed_loops(seg, center, basis)
    loops.sort(key=lambda q: -q["span"])
    nested, small = [], []
    for i, q in enumerate(loops):
        if any(contains(outer, q["points"][0]) for outer in loops[:i]):
            nested.append(i)
        elif .002 <= q["span"] <= .022 and q["length"] < .075:
            small.append(q["interval"])
    merged = []
    for low, high in sorted(small):
        if not merged or low > merged[-1][1] + .0002:
            merged.append([low, high])
        else:
            merged[-1][1] = max(high, merged[-1][1])
    gaps = [round(b[0] - a[1], 6) for a, b in zip(merged, merged[1:])]
    return dict(from_tip=round(float(offset), 6), closed=len(loops), open_or_branch=open_count,
                nested=len(nested), small_non_nested=len(small), projected_groups=len(merged),
                projected_lateral_gaps=gaps, spans=[round(q["span"], 5) for q in loops[:12]])


def probe_arm(candidate, sign, height, mid, lateral):
    # Local coordinates: lateral distance outwards, signed depth, distance below top.
    t = candidate[(candidate[:, :, 0] * sign).max(axis=1) > .095]
    if not len(t):
        return dict(status="no outer triangles")
    t[:, :, 0] *= sign
    cloud = t.reshape(-1, 3)
    reach = float(np.quantile(cloud[:, 0], .999))
    gate = max(.10, .73 * reach)
    outer = cloud[(cloud[:, 0] > gate) & (cloud[:, 2] > .25) & (cloud[:, 2] <= .605)]
    if not len(outer):
        return dict(status="outer terminal branch not located", gate=gate)
    end = float(np.quantile(outer[:, 2], .9998))
    warnings = []
    if not .32 < end < .58:
        warnings.append("Distal endpoint may be sleeve or coat. Check the reported coordinates.")
    guide = cloud[(cloud[:, 0] > max(.10, .60 * reach)) & (cloud[:, 2] > end - .100)
                  & (cloud[:, 2] < end + .005)]
    anchors = []
    for d in np.arange(end - .080, end - .008, .008):
        block = guide[abs(guide[:, 2] - d) < .0035]
        if len(block):
            anchors.append(np.median(block, axis=0))
    if len(anchors) >= 4:
        a = np.array(anchors)
        slope = np.polyfit(a[:, 2], a[:, :2], 1)[0]
        slope = np.clip(slope, [-.25, -.65], [1., .65])
    else:
        slope = np.zeros(2)
        warnings.append("Short trajectory, fallback to horizontal sections.")
    axis = np.array([*slope, 1.])
    axis /= np.linalg.norm(axis)
    east = np.array([1., 0., -slope[0]])
    east /= np.linalg.norm(east)
    basis = np.column_stack((east, np.cross(axis, east)))
    terminal = outer[outer[:, 2] >= end - .040]
    tip = terminal[(terminal @ axis).argmax()].astype(np.float64)
    mask = (t[:, :, 0].max(axis=1) > max(.095, tip[0] - .150)) & (t[:, :, 2].max(axis=1) > end - .230)
    tri = t[mask]
    values = (tri @ axis) - float(tip @ axis)
    low, high = values.min(axis=1), values.max(axis=1)
    records = []
    for s in np.arange(.002013, .155, .0025):
        segments = cross_section(tri, values, low, high, -s)
        records.append(section_record(segments, tip - s * axis, basis, s))
    finger = [r for r in records if r["from_tip"] <= .061]
    cuff = [r for r in records if .055 <= r["from_tip"] <= .15]
    if max(r["small_non_nested"] for r in finger) < 2:
        warnings.append("No simultaneous separated small sections found near tip. Check for merged fingers.")
    if not any(r["nested"] for r in cuff):
        warnings.append("No nested sections at wrist. Inspect cuff opening and possible glove contact.")
    local = np.array([sign * tip[0], tip[1], .5 - tip[2]])
    if lateral == 1:
        local[[0, 1]] = local[[1, 0]]
    return dict(status="sampled", warnings=warnings, outer_gate=gate,
                tip_BU=(height * local + mid).tolist(), tip_below_top=float(tip[2]),
                axis_outward_depth_down=axis.tolist(),
                distal_max_small=max(r["small_non_nested"] for r in finger),
                distal_stations_with_two_or_more=sum(r["small_non_nested"] >= 2 for r in finger),
                distal_max_projected_groups=max(r["projected_groups"] for r in finger),
                cuff_stations_with_nested=sum(r["nested"] > 0 for r in cuff),
                cuff_stations=len(cuff), sections=records)


def inspect_glb(source):
    raw = inventory(source)
    old_objects = {o.as_pointer() for o in bpy.data.objects}
    old_images = {i.as_pointer() for i in bpy.data.images}
    status = bpy.ops.import_scene.gltf(filepath=str(source), import_pack_images=True,
                                       merge_vertices=False, import_shading="NORMALS",
                                       import_select_created_objects=False, import_scene_as_collection=False)
    if status != {"FINISHED"}:
        raise RuntimeError(f"Blender GLB import {status}")
    bpy.context.view_layer.update()
    objects = [o for o in bpy.data.objects if o.as_pointer() not in old_objects
               and o.type == "MESH" and len(o.data.vertices) > 0]
    images = [dict(name=i.name, format=i.file_format, size_px=list(i.size),
                   channels=i.channels, color_space=i.colorspace_settings.name,
                   packed=bool(i.packed_file)) for i in bpy.data.images if i.as_pointer() not in old_images]
    if not objects:
        raise ValueError("GLB imported without any mesh")
    records = [mesh_record(o) for o in objects]
    total = sum(r["triangles"] for r in records)
    low = np.min([r["min_BU"] for r in records], axis=0)
    high = np.max([r["max_BU"] for r in records], axis=0)
    dims = high - low
    scene = dict(blender_version=bpy.app.version_string, mesh_objects=records,
                 images=images, vertices=sum(r["vertices"] for r in records),
                 triangles=total, triangles_match_default=total == raw["triangles_default_scene"],
                 min_BU=low.tolist(), max_BU=high.tolist(), dimensions_BU=dims.tolist(),
                 unit_system=bpy.context.scene.unit_settings.system)
    lateral = int(np.argmax(dims[:2]))
    probe = dict(lateral_axis="XY"[lateral], vertical="+Z", height_BU=float(dims[2]),
                 distance_unit="fraction of neck-to-sole world Z span",
                 scope="Local section candidates, not finger counts, visibility proof or topology certification.")
    if dims[2] <= 0 or dims[lateral] > 1.15 * dims[2]:
        probe["warning"] = "Unexpected axis or proportions. A-pose probing skipped."
    else:
        data, clue = candidate_data(objects, low, high, lateral, 1-lateral)
        probe["facing_clue"] = clue
        if data is not None:
            for sign in (-1, 1):
                key = ("+" if sign > 0 else "-") + "XY"[lateral]
                probe[key] = probe_arm(data, sign, dims[2], .5 * (low + high), lateral)
        else:
            probe["warning"] = "No triangles in the expected arm span."
    return dict(glb=raw, blender=scene, hand_cuff_probe=probe, caveats=[
        "Raw GLB counts come from accessors. Blender totals cover all imported mesh objects before modifiers.",
        "Index boundary edges can be UV or normal seams. No global welding, self-intersection or manifold certification.",
        "Arm sections use a fitted local axis and mirrored outward coordinate; world-axis signs are not character sides.",
        "Closed paths reconnect section endpoints within a 0.00001 grid. Small loops are 0.002 to 0.022 of body height.",
        "Projected lateral gaps ignore other layers and viewing occlusion. Check the tip coordinates, separate digits and cuff opening visually."
    ])


def main():
    source_arg, output_arg = sys.argv[sys.argv.index("--") + 1:]
    source, output = Path(source_arg).resolve(), Path(output_arg).resolve()
    if source.suffix.lower() != ".glb" or output.suffix.lower() != ".json" or source == output:
        raise ValueError("Expected -- input.glb output.json")
    if bpy.data.filepath:
        raise RuntimeError("Start Blender with --factory-startup without an existing .blend file")
    report = inspect_glb(source)
    with source.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != report["glb"]["sha256"]:
            raise RuntimeError("GLB changed during inspection")
    report["input_sha256_rechecked"] = True
    encoded = json.dumps(report, ensure_ascii=False, allow_nan=False, indent=2)
    output.write_text(encoded + "\n", encoding="utf-8")
    print("INSPECT", report["glb"]["triangles_default_scene"], report["blender"]["triangles"],
          report["blender"]["dimensions_BU"], "images", len(report["glb"]["images"]))
    for side, info in report["hand_cuff_probe"].items():
        if side.startswith(("+", "-")):
            print(side, {k: v for k, v in info.items() if k != "sections"})


if __name__ == "__main__":
    main()

