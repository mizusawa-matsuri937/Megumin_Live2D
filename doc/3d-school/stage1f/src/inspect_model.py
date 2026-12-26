"""Read-only round-trip, preservation and static geometry audit for stage 1F.

Run from stage1f with Blender -b --factory-startup --disable-autoexec
--python-exit-code 11 -P src/inspect_model.py after the two work/root exports.
Use -- --base-only to test with just 1E. Temporary exports go under work/qa*.
The mesh predicates are reused from the unchanged sibling stage1e/src/audit.py.
"""
import hashlib
import json
import runpy
import sys
import tempfile
from collections import Counter
from pathlib import Path

import bpy
import numpy as np

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
OLD = ROOT.parent / "stage1e"
AUDIT = runpy.run_path(str(OLD/"src/audit.py"))
ORIGINAL = OLD/"Megumin_School_Outfit_1E.blend"
CANDIDATE = ROOT/"Megumin_School_Outfit_1F.blend"
ALLOWED = {"face", "hair", "hat"}
SCENE_CAMERAS = json.loads((ROOT.parent/"stage0/rig/cameras.json").read_text())["cameras"]


def sha(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def reopen(file, key):
    """Re-export in a fresh scratch directory and check exact input identity."""
    argv = sys.argv[:]
    stem = ROOT/"work/root"/key
    with tempfile.TemporaryDirectory(prefix="qa_read_", dir=ROOT/"work") as folder:
        output = Path(folder)/key
        try:
            sys.argv = argv[:argv.index("--")] if "--" in argv else argv
            sys.argv = sys.argv + ["--", "--source", str(file), "--angles", "",
                                   "--save-tri", "--out", str(output)]
            runpy.run_path(str(ROOT/"src/build.py"))
        finally:
            sys.argv = argv
        assert Path(bpy.data.filepath).resolve() == file.resolve()
        for ext in (".tri",".json"):
            assert output.with_suffix(ext).read_bytes() == stem.with_suffix(ext).read_bytes(), (
                "On-disk model disagrees with work/root export", key, ext)
    index = json.loads(stem.with_suffix(".json").read_text())
    stream = stem.with_suffix(".tri").read_bytes()
    p = 0
    records = {}
    for name, obj in index.items():
        n = obj["tri"]*23*4
        records[name] = dict(part=obj["part"], vertices=obj["vertices"], triangles=obj["tri"],
                             sha256=hashlib.sha256(stream[p:p+n]).hexdigest())
        p += n
    assert p == len(stream)
    return records, dict(tri_sha256=hashlib.sha256(stream).hexdigest(),
                         index_sha256=sha(stem.with_suffix(".json")),
                         exact_reopen=True, meshes=len(index), triangles=p//92)


def cameras(scene):
    items = []
    assert len(SCENE_CAMERAS) == 7
    for shot in SCENE_CAMERAS:
        scene.frame_set(shot["frame"])
        cam = scene.camera
        assert cam.name == shot["name"] and cam.data.type == shot["type"]
        assert cam.data.sensor_fit == shot["sensor_fit"]
        assert not cam.data.show_background_images
        assert abs(cam.data.shift_x)+abs(cam.data.shift_y) < 1e-6
        assert np.allclose(cam.matrix_world.translation,shot["location_m"],atol=1e-6,rtol=0)
        assert np.allclose(-cam.matrix_world.col[2].xyz,shot["view_axis"],atol=2e-6,rtol=0)
        if cam.data.type == "ORTHO":
            assert abs(cam.data.ortho_scale-shot["ortho_height_m"]) < 1e-6
        else:
            assert (cam.data.lens,cam.data.sensor_height) == (shot["lens_mm"],shot["sensor_height_mm"])
        items.append(cam.name)
    scene.frame_set(1)
    return items


def static_checks(scene, meshes):
    blocks = [scene,*scene.objects,*bpy.data.meshes,*bpy.data.materials,*bpy.data.node_groups,
              *[m.node_tree for m in bpy.data.materials if m.node_tree]]
    animated = [b.animation_data for b in blocks if b.animation_data]
    checks = dict(
        armatures=sum(o.type=="ARMATURE" for o in scene.objects),
        shape_key_meshes=sum(bool(o.data.shape_keys) for o in meshes),
        constraints=sum(len(o.constraints) for o in meshes),
        mesh_modifiers=sum(len(o.modifiers) for o in meshes),
        actions=sum(bool(a.action) for a in animated),
        nla_tracks=sum(len(a.nla_tracks) for a in animated),
        drivers=sum(len(a.drivers) for a in animated),
        linked_libraries=len(bpy.data.libraries),
        material_image_nodes=sum(n.type=="TEX_IMAGE" for b in [*bpy.data.node_groups,
            *[m.node_tree for m in bpy.data.materials if m.node_tree]] for n in b.nodes),
        unpacked_external_images=sum(im.source=="FILE" and not im.packed_file for im in bpy.data.images))
    return checks


def crossed(a,b):
    info = AUDIT["crossings"](a,b)
    return info[0] if info else {"bvh_pairs":0,"crossing_pairs":0,"edge_or_unresolved_pairs":0}


def topology(meshes):
    """Manifold and outward checks per connected shell, on the evaluated mesh."""
    dg = bpy.context.evaluated_depsgraph_get()
    mm = bpy.context.scene.unit_settings.scale_length*1000
    objects = {}
    totals = {p:Counter() for p in sorted(ALLOWED)}
    issues = {}
    for o in sorted(meshes,key=lambda ob:ob.name):
        if o.get("piece") not in ALLOWED and o.name!="01_Neck":
            continue
        item = AUDIT["Part"](o,dg,mm)
        objects[o.name]=item
        if o.name=="01_Neck":
            continue
        counts = item.record["counts"]
        self_contact = crossed(item,item)
        counts.update(self_crossing_pairs=self_contact["crossing_pairs"],
                      self_ambiguous_pairs=self_contact["edge_or_unresolved_pairs"])
        totals[item.part].update(counts)
        totals[item.part]["objects"] += 1
        errors = {k:v for k,v in counts.items() if v and k not in
                  ("vertices","polygons","triangles","edges","islands")}
        if errors:
            issues[item.name]=dict(counts=errors, self_contact=self_contact,
                examples={k:v["examples"] for k,v in item.record["topology_issues"].items() if v["count"]})
    return objects,dict(totals=totals,issues=issues)


def geometry(parts):
    shell = parts["Hat • Hollow crown & gold edged brim"]
    # hat._loft appends the lining pole then the outer tip pole. Verify that
    # this pole is attached to the hanging ornament on each actual mesh.
    tip = shell.points[-1]
    top = shell.points[shell.points[:,2].argmax()]
    loop = parts["Hat • Loop"].points.mean(0)
    loop_dist = np.linalg.norm(tip-loop)
    badges = {n:ob.box for n,ob in parts.items() if n.startswith(("Hat • Cross.","Hat • Seal."))}
    assert len(badges)==6
    assert tip[0]<0<tip[1] and top[0]>tip[0] and top[1]<tip[1] and top[2]>tip[2]
    assert loop_dist<8 and all(pair[1][1]<0 for pair in badges.values())
    brim = shell.points[shell.points[:,1].argmin()]
    hat = dict(apex_xyz_mm=top.round(3).tolist(), tip_xyz_mm=tip.round(3).tolist(),
               apex_to_tip_xyz_mm=(tip-top).round(3).tolist(), loop_center_mm=loop.round(3).tolist(),
               tip_to_loop_center_mm=round(float(loop_dist),3), forward_brim_vertex_mm=brim.round(3).tolist(),
               badges_xyz_bounds_mm=badges)
    head = parts["Face.Head"]
    crown = head.points[head.points[:,2].argmax()]
    chin = head.points[head.points[:,2].argmin()]
    joins = {}
    for n in ("01_Neck","Face.Ear.L","Face.Ear.R"):
        pair = crossed(head,parts[n])
        joins[n] = {"crossing_pairs":pair["crossing_pairs"],"bounds_mm":parts[n].box,
                    "junction_bounds_mm":pair.get("segment_midpoint_bounds_mm")}
    # A hat/hair seam may be deliberate. Report it separately from self-crossings.
    hair_contacts = {}
    closest = (float("inf"),"")
    for name,part in parts.items():
        if part.part!="hair":continue
        pair = crossed(shell,part)
        if pair["bvh_pairs"]:
            hair_contacts[name] = dict(crossing_pairs=pair["crossing_pairs"],
                                       junction_bounds_mm=pair.get("segment_midpoint_bounds_mm"))
        distance = min(shell.bvh.find_nearest(p)[3] for p in part.points)
        closest = min(closest,(distance,name))
    return dict(hat=hat, crown_xyz_mm=crown.round(3).tolist(), chin_xyz_mm=chin.round(3).tolist(),
                head_joins=joins, hat_vs_head_crossings=crossed(shell,head)["crossing_pairs"],
                hat_vs_hair=hair_contacts,
                nearest_hair_vertex_to_hat=dict(distance_mm=round(closest[0],5),object=closest[1]))


def inspect(file, key):
    digest = sha(file)
    records, checks = reopen(file,key)
    scene = bpy.context.scene
    meshes = [ob for ob in scene.objects if ob.type=="MESH"]
    assert {m.name for m in meshes} == records.keys()
    checks["blend_sha256"] = digest
    checks["blend"] = file.name
    checks["cameras_match_stage0"] = cameras(scene)
    checks["static"] = static_checks(scene,meshes)
    checks["packed_images"] = sum(bool(im.packed_file) for im in bpy.data.images)
    parts, checks["topology"] = topology(meshes)
    checks["geometry"] = geometry(parts)
    assert digest == sha(file)
    print(key, checks["meshes"], "meshes", checks["triangles"], "triangles", checks["static"])
    print(key, "topology issues",list(checks["topology"]["issues"]))
    g = checks["geometry"]
    print(key, "tip",g["hat"]["tip_xyz_mm"], "hat/hair junctions",len(g["hat_vs_hair"]),
          g["nearest_hair_vertex_to_hat"])
    return records, checks


def main():
    assert bpy.app.background and "--factory-startup" in sys.argv and not bpy.data.filepath
    base_only = "--base-only" in sys.argv
    out = ROOT/("work/qa_integrity.json" if base_only else "review/integrity.json")
    out.parent.mkdir(exist_ok=True,parents=True)
    result = {
        "blender": bpy.app.version_string,
        "method":{
            "reopen":"Open each .blend with auto-execution off and serialize its evaluated meshes again. Compare .tri and .json byte for byte to work/root. Sign the per-object stream of world positions, corner normals, base sRGB, shade and line strength.",
            "scope":"Only face, hair and hat may differ. Protected geometry includes 01_Neck. Camera type, pose, view size and camera overlays are checked against the seven stage 0 cameras.",
            "topology":"Stage 1E audit predicates. Count boundary, nonmanifold and inconsistently wound edges, singular vertices, duplicate or folded faces, degenerate triangles and nonpositive shell volumes on all face/hair/hat meshes. A self-crossing needs two nonadjacent triangles cut by both planes over >0.00001 mm. Coplanar, edge, containment and shared-vertex cases are not a clearance test.",
            "hat":"Highest felt vertex to folded outer cap centre, checked against the tassel attachment. Negative X is character right, positive Y is rear. Four X bars and two seals must stay on the front. Hair-to-hat distance samples vertices only.",
            "contacts":"Head/ear and head/neck joins are intentional. Hat/lock crossings are separate from self-crossings. Neither contact count nor individual vertex distance proves appearance."
        }}
    models = [("1E",ORIGINAL,"base")]
    if not base_only: models.append(("1F",CANDIDATE,"final"))
    inventory = {}
    for label, file, key in models:
        inventory[label], result[label] = inspect(file,key)
    assert result["1E"]["tri_sha256"]=="dd808f0a5ebc453e54678d63f29a6871f5c1f3ee5058a99ae3f13fe45a5df64c"
    if not base_only:
        kept = {k:{n:r for n,r in model.items() if r["part"] not in ALLOWED}
                for k,model in inventory.items()}
        assert "01_Neck" in kept["1E"] and kept["1F"] == kept["1E"], "Protected mesh mismatch"
        result["protected"] = dict(exact_match=True, count=len(kept["1E"]),
            groups=Counter(r["part"] for r in kept["1E"].values()), objects=kept["1E"])
        print("Protected objects",result["protected"]["count"],"identical")
    out.write_text(json.dumps(result, ensure_ascii=False, indent=1, allow_nan=False)+"\n")
    print("Saved",out)
    for label in inventory:
        assert not any(result[label]["static"].values()), result[label]["static"]
        assert not result[label]["topology"]["issues"], "Review topology in " + str(out)
        assert all(p["crossing_pairs"] for p in result[label]["geometry"]["head_joins"].values())

if __name__=="__main__":
    main()
