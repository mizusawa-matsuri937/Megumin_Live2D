"""Blender 5.3 background / read-only D02 mesh survey. See README.md for invocation."""

import csv
import hashlib
import json
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector
from mathutils.interpolate import poly_3d_calc


OUT = Path(__file__).resolve().parent
EXPECTED = OUT.parents[2] / "stage1g/blender_d02/model/Megumin_04_D02.blend"
assert Path(bpy.data.filepath).resolve() == EXPECTED.resolve()
scene = bpy.context.scene
assert scene.name.startswith("D02")
(obj,) = (item for item in scene.objects if item.type == "MESH")
mesh = obj.data
assert not obj.modifiers and not mesh.shape_keys
assert len(mesh.polygons) * 3 == len(mesh.loops)
assert np.allclose(np.array(obj.matrix_world.to_3x3()), np.eye(3))
origin = np.array(obj.matrix_world.translation, dtype=np.float64)
assert origin[0] == 0 and origin[2] == 0
y0 = float(origin[1])


def export_csv(name, header, rows):
    with (OUT / name).open("w", newline="", encoding="utf-8") as handle:
        data = csv.writer(handle)
        data.writerow(header)
        data.writerows(
            [f"{item:.7f}" if isinstance(item, (float, np.floating)) else item
             for item in row]
            for row in rows
        )


def dimensions():
    coords = np.empty(3 * len(mesh.vertices), dtype=np.float32)
    mesh.vertices.foreach_get("co", coords)
    points = coords.reshape(-1, 3) + origin[np.newaxis, :]
    x, y, z = points.T
    # The chin is in front of the short rear hair, between the two long locks.
    lower_face = points[(x > 0.155) & (abs(y - y0) < 0.050)]
    chin = lower_face[lower_face[:, 2].argmin()]
    crown_z = z.max()
    H = crown_z - chin[2]
    camera = next(cam for cam in scene.objects if cam.name.startswith("01    Front"))
    assert camera.data.type == "ORTHO" and camera.data.shift_y == 0
    assert np.allclose(np.array(camera.matrix_world.to_3x3()),
                       np.array([[0, 0, 1], [1, 0, 0], [0, 1, 0]]), atol=1e-6)
    image_height = scene.render.resolution_y
    px_scale = image_height / camera.data.ortho_scale

    def pixel_y(height):
        return image_height / 2 - (height - camera.location.z) * px_scale

    tips = {}
    for name, sign in [("character_right", -1), ("character_left", 1)]:
        side = points[sign * (y - y0) > 0]
        tip = side[side[:, 2].argmin()]
        tips[name] = dict(
            xyz_BU=tip.tolist(), tip_y_px=pixel_y(tip[2]),
            below_chin_H=(chin[2] - tip[2]) / H,
        )
    with EXPECTED.open("rb") as source:
        digest = hashlib.file_digest(source, "sha256").hexdigest()
    summary = dict(
        source=EXPECTED.name, sha256=digest, blender=bpy.app.version_string,
        scene=scene.name, saved_frame=scene.frame_current,
        frame_camera=scene.camera.name, unit_system=scene.unit_settings.system,
        object=obj.name, vertices=len(mesh.vertices), triangles=len(mesh.polygons),
        material=mesh.materials[0].name,
        packed_images=[dict(name=n.image.name, size=list(n.image.size),
                            packed=bool(n.image.packed_file))
                       for n in mesh.materials[0].node_tree.nodes if n.type == "TEX_IMAGE"],
        world_origin_BU=origin.tolist(),
        world_axes={"forward": "+X", "character_left": "+Y", "up": "+Z"},
        world_bbox_min_BU=points.min(axis=0).tolist(),
        world_bbox_max_BU=points.max(axis=0).tolist(),
        crown_z_BU=crown_z, chin_xyz_BU=chin.tolist(), H_BU=H,
        full_mesh_height_H=np.ptp(z) / H, hair_width_H=np.ptp(y) / H,
        front_projection=dict(width_px=scene.render.resolution_x, height_px=image_height,
                              pixels_per_BU=px_scale, H_px=H * px_scale,
                              crown_y_px=pixel_y(crown_z), chin_y_px=pixel_y(chin[2])),
        locks=tips,
    )
    (OUT / "d02.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False)
                                  + "\n", encoding="utf-8")
    return points, chin[2], H


def locks(points, chin_z, H):
    # Evaluate actual edge/plane intersections, not nearest vertices.
    indices = np.empty(2 * len(mesh.edges), dtype=np.int32)
    mesh.edges.foreach_get("vertices", indices)
    edges = indices.reshape(-1, 2)
    keep = (points[:, 2] <= chin_z - .05 * H)
    cut = edges[keep[edges[:, 0]] | keep[edges[:, 1]]]
    a = points[cut[:, 0]]
    b = points[cut[:, 1]]
    rows = []
    for d in range(5, 62):
        plane = chin_z - H * (d / 100)
        crossing = (a[:, 2] > plane) != (b[:, 2] > plane)
        first = a[crossing]
        delta = b[crossing] - first
        weight = (plane - first[:, 2]) / delta[:, 2]
        xy = first[:, :2] + weight[:, None] * delta[:, :2]
        for side, sign in [("character_right", -1), ("character_left", 1)]:
            lock = xy[sign * (xy[:, 1] - y0) > 0]
            rear, front = lock[:, 0].min(), lock[:, 0].max()
            inner, outer = np.abs(lock[:, 1] - y0).min(), np.abs(lock[:, 1] - y0).max()
            rows.append([d / 100, plane, side, rear, front,
                         lock[:, 1].min(), lock[:, 1].max(),
                         rear / H, front / H, inner / H, outer / H])
    export_csv("locks.csv",
               ["below_chin_H", "z_BU", "side", "x_rear_BU", "x_front_BU",
                "y_min_BU", "y_max_BU", "x_rear_H", "x_front_H",
                "abs_y_offset_inner_H", "abs_y_offset_outer_H"], rows)


def neck():
    # In this packed material R selects hair, G selects iris and B selects sclera.
    nodes = mesh.materials[0].node_tree.nodes
    texture = next(n.image for n in nodes if n.type == "TEX_IMAGE" and "regions" in n.label)
    assert texture.packed_file
    width, height = texture.size

    def hit(start, direction, component):
        ok, point, _, index = obj.ray_cast(start, direction)
        if not ok:
            return (None, None)
        face = mesh.polygons[index]
        weights = poly_3d_calc([mesh.vertices[i].co for i in face.vertices], point)
        uv = sum((mesh.uv_layers.active.data[i].uv * w
                  for i, w in zip(face.loop_indices, weights)), Vector((0., 0.)))
        sample = (int(uv.y * height) % height) * width + int(uv.x * width) % width
        red = texture.pixels[4 * sample]
        return point[component], red

    upward, horizontal = [], []
    for y_step in range(-70, 71, 5):
        dy = y_step / 1000
        for x_step in range(-80, 201, 5):
            x = x_step / 1000
            upward.append([x, y0 + dy, dy, *hit((x, dy, .340), (0, 0, 1), 2)])
        for z_step in range(370, 486, 5):
            z = z_step / 1000
            origin_local = (.015, dy, z)
            horizontal.append([z, y0 + dy, dy, *hit(origin_local, (-1, 0, 0), 0),
                               *hit(origin_local, (1, 0, 0), 0)])
    export_csv("underside.csv", ["x_BU", "y_BU", "y_offset_BU", "hit_z_BU", "hair_R"],
               upward)
    export_csv("neck.csv", ["z_BU", "y_BU", "y_offset_BU", "rear_x_BU", "rear_hair_R",
                            "forward_x_BU", "forward_hair_R"], horizontal)


if __name__ == "__main__":
    locks(*dimensions())
    neck()
