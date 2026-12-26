"""Read-only static inspection of the school uniform blend.

blender -b path.blend --python-exit-code 11 -P audit.py -- report.json

Only the named JSON is written. All spatial measurements are world millimetres.
Topology is evaluated at the saved frame. Visibility probes indicate potential
exposure of a contact line, not the severity of a visual defect.
"""
import hashlib
import itertools
import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

EPS = 0.00001  # mm, numerical tolerance for transverse segment intersections
AREA = 1e-8  # mm^2
REMOVABLE = ("hat", "coat", "shawl")
VIEWS = {
    f"{yaw:+d}": Vector((math.sin(math.radians(yaw)), -math.cos(math.radians(yaw)), 0))
    for yaw in (0, 45, -45, 90, -90, 135, -135, 180)
}
VIEWS["top"] = Vector((0, 0, 1))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def xyz(co):
    return [round(float(x), 5) for x in co]


def dot(a, b):
    return np.sum(a * b, axis=-1)


def box(p):
    return [xyz(p.min(0)), xyz(p.max(0))]


def samples(ids, positions):
    return {"count": len(ids), "examples": [
        {"id": int(i), "mm": xyz(positions(i))} for i in ids[:4]
    ]}


def topology(m, points, triangles):
    """Keep Blender's triangle IDs. BMesh is a scratch copy for edge incidence."""
    bm = bmesh.new()
    bm.from_mesh(m)
    bm.verts.ensure_lookup_table()
    bm.edges.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    parent = list(range(len(points)))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    edge_ids = defaultdict(list)
    for e in bm.edges:
        i, j = (v.index for v in e.verts)
        a, b = find(i), find(j)
        if a != b:
            parent[b] = a
        n = len(e.link_faces)
        issue = "wire" if n == 0 else "boundary" if n == 1 else "overfull" if n > 2 else (
            "winding" if not e.is_contiguous else None)
        if issue:
            edge_ids[issue].append(e.index)
        if np.max(np.abs(points[i] - points[j])) < EPS:
            edge_ids["collapsed"].append(e.index)

    def edge_center(idx):
        a, b = bm.edges[idx].verts
        return (points[a.index] + points[b.index]) * 0.5

    issues = {key: samples(edge_ids[key], edge_center) for key in
              ("boundary", "wire", "overfull", "winding", "collapsed")}
    singular = [v.index for v in bm.verts if not v.is_manifold]
    issues["nonmanifold_vertices"] = samples(singular, lambda i: points[i])
    issues["loose_vertices"] = samples([v.index for v in bm.verts if not v.link_edges], lambda i:points[i])
    ids = np.array([find(i) for i in range(len(points))])
    tri_ids = ids[triangles[:, 0]]
    p = points[triangles]
    cross = np.cross(p[:, 1]-p[:, 0], p[:, 2]-p[:, 0])
    area = np.linalg.norm(cross, axis=1) * 0.5
    degenerate = np.flatnonzero(area < AREA)
    issues["degenerate_triangles"] = samples(degenerate, lambda i: p[i].mean(0))
    polygon = np.array([t.polygon_index for t in m.loop_triangles], dtype=int)
    areas = np.bincount(polygon, weights=area, minlength=len(m.polygons))
    # A folded quad may pass all tests of non-adjacent triangles and edge winding.
    vec_area = np.column_stack([np.bincount(polygon, weights=vec, minlength=len(m.polygons))
                                for vec in cross.T])
    folded = np.unique(polygon[(dot(cross,vec_area[polygon])<=0)&(area>=AREA)])
    issues["folded_face_candidates"] = samples(folded, lambda i:points[list(m.polygons[int(i)].vertices)].mean(0))
    zero = np.flatnonzero(areas < AREA)
    issues["degenerate_faces"] = samples(zero, lambda i: points[list(m.polygons[int(i)].vertices)].mean(0))
    seen = set()
    duplicate = []
    point_keys = [tuple(x) for x in np.rint(points/EPS).astype(np.int64).tolist()]
    for poly in m.polygons:
        key = tuple(sorted(point_keys[v] for v in poly.vertices))
        if key in seen:
            duplicate.append(poly.index)
        seen.add(key)
    issues["duplicate_faces"] = samples(duplicate, lambda i: points[list(m.polygons[i].vertices)].mean(0))
    shells = []
    defective = {ids[i] for i in singular}
    for bad in ("winding", "overfull", "boundary", "wire"):
        defective.update(ids[bm.edges[i].verts[0].index] for i in edge_ids[bad])
    for root in np.unique(ids):
        coords = points[ids == root]
        q = p[tri_ids == root] - coords.mean(0)
        volume = float(dot(q[:, 0], np.cross(q[:, 1], q[:, 2])).sum() / 6)
        direction = ("undetermined" if root in defective else "inward" if volume < -1e-8
                     else "outward" if volume > 1e-8 else "zero_volume")
        shells.append({"vertices": len(coords), "triangles": len(q), "bounds_mm": box(coords),
                       "signed_volume_mm3": round(volume, 8), "orientation": direction})
    bm.free()
    return issues, shells, dict(vertices=len(points), polygons=len(m.polygons),
                                triangles=len(triangles), edges=len(m.edges),
                                islands=len(shells), inward=sum(k["orientation"] == "inward" for k in shells),
                                zero_volume=sum(k["orientation"] == "zero_volume" for k in shells),
                                nonmanifold_edges=sum(issues[i]["count"] for i in ("boundary","overfull","wire")),
                                **{key: val["count"] for key, val in issues.items()})


class Part:
    def __init__(self, ob, deps, mm):
        obj = ob.evaluated_get(deps)
        m = obj.to_mesh()
        m.calc_loop_triangles()
        self.name = ob.name
        self.part = ob.get("piece", "unknown")
        self.points = np.array([obj.matrix_world @ v.co for v in m.vertices], np.float64) * mm
        assert np.isfinite(self.points).all() and len(m.loop_triangles), self.name
        self.tri = np.array([t.vertices[:] for t in m.loop_triangles], np.int32)
        self.poly = np.array([t.polygon_index for t in m.loop_triangles], np.int32)
        self.bvh = BVHTree.FromPolygons(self.points.tolist(), self.tri.tolist(), all_triangles=True)
        self.box = box(self.points)
        issues, shells, counts = topology(m, self.points, self.tri)
        materials = [i.name if i else None for i in m.materials]
        slots = Counter(p.material_index for p in m.polygons)
        counts["missing_material_faces"] = sum(n for i,n in slots.items() if i>=len(materials) or materials[i] is None)
        self.record = dict(piece=self.part, bounds_mm=self.box, counts=counts,
                           material_slots=materials, material_usage={str(k):v for k,v in sorted(slots.items())},
                           uv_layers=list(m.uv_layers.keys()), islands=shells, topology_issues=issues,
                           collections=sorted(x.name for x in ob.users_collection),
                           modifiers=[m.type for m in ob.modifiers],
                           visible=ob.visible_get(), renderable=not ob.hide_render,
                           shape_keys=bool(ob.data.shape_keys), transform_determinant=obj.matrix_world.determinant())
        obj.to_mesh_clear()


def cut(a, b):
    """Intersection of triangle a with plane b. Discard point or edge-only contact."""
    norm = np.cross(b[:,1]-b[:,0], b[:,2]-b[:,0])
    norm /= np.maximum(np.linalg.norm(norm, axis=1,keepdims=True),1e-20)
    dist = dot(a-b[:,0:1], norm[:,None])
    return norm, dist


def endpoints(points, dists, axis):
    nxt = np.roll(points, -1, axis=1)
    d2 = np.roll(dists, -1, axis=1)
    crossed = (dists<=0) != (d2<=0)
    t = np.divide(dists, dists-d2, out=np.zeros_like(dists), where=crossed)
    xyzs = points + t[:,:,None]*(nxt-points)
    offsets = dot(xyzs,axis[:,None])
    low = np.where(crossed, offsets, np.inf).min(1)
    high = np.where(crossed, offsets, -np.inf).max(1)
    ref = xyzs[np.arange(len(axis)), crossed.argmax(axis=1)]
    return low,high,ref


def crossings(a, b):
    """Return physically crossing, positive-length segments. Retain ambiguous contacts separately."""
    pairs = a.bvh.overlap(b.bvh)
    if a is b:
        pairs = [(i,j) for i,j in pairs if i<j and a.poly[i]!=a.poly[j]
                 and not set(a.tri[i]).intersection(a.tri[j])]
    if not pairs:
        return None
    ids = np.array(sorted(pairs), dtype=np.int32)
    P, Q = a.points[a.tri[ids[:,0]]], b.points[b.tri[ids[:,1]]]
    nQ,dP = cut(P,Q)
    nP,dQ = cut(Q,P)
    direction = np.cross(nP,nQ)
    length = np.linalg.norm(direction, axis=1)
    proper = (length>1e-8) & (dP.min(1)<-EPS) & (dP.max(1)>EPS) & (dQ.min(1)<-EPS) & (dQ.max(1)>EPS)
    j = np.flatnonzero(proper)
    axis = direction[j]/length[j,None]
    aa,ab,reference = endpoints(P[j],dP[j],axis)
    ba,bb,_ = endpoints(Q[j],dQ[j],axis)
    lower,upper = np.maximum(aa,ba), np.minimum(ab,bb)
    span = upper-lower
    center = reference+(((lower+upper)*.5-dot(reference,axis))[:,None]*axis)
    good = span>EPS
    j = j[good]
    points = center[good]
    lengths = span[good]
    total = len(ids)
    report = dict(bvh_pairs=total, crossing_pairs=len(j), edge_or_unresolved_pairs=total-len(j))
    if total>len(j):
        other=np.setdiff1d(np.arange(total), j, assume_unique=True)[:3]
        report["unresolved_examples"] = [{"triangles": ids[t].tolist(),
            "face_A_center_mm": xyz(P[t].mean(0))} for t in other]
    if len(j):
        report["segment_midpoint_bounds_mm"]=box(points)
        report["crossing_length_mm"]=round(float(lengths.sum()),4)
        report["examples"]=[{"midpoint_mm":xyz(points[t]),"triangles":ids[j[t]].tolist(),
                               "faces":[int(a.poly[ids[j[t],0]]),int(b.poly[ids[j[t],1]])]}
                              for t in np.argsort(-lengths)[:4]]
    return report,points,lengths


def exposed(points,lengths,bvh):
    """Probe 9 directions, stop 0.05 mm short of the measured junction to avoid self-hits."""
    if not len(points):return {}
    # Mix spatially distributed samples with the longest segments.
    ids=sorted(set(np.linspace(0,len(points)-1,min(18,len(points)),dtype=int)).union(np.argsort(-lengths)[:6]))
    result={}
    for name,d in VIEWS.items():
        for i in ids:
            target=Vector(points[i])
            if bvh.ray_cast(target+3000*d, -d, 2999.95)[0] is None:
                result[name]=xyz(points[i])
                break
    return result


def role(a,b):
    parts={a.part,b.part}
    names=a.name+' '+b.name
    if a is b:return "self"
    if len(parts)==1:
        if a.part=="hair":return "layered_locks_or_highlights"
        if a.part=="face":return "face_seam_review"
        if a.part in {"boots","hat","shawl","coat"}:return "attached_detail_or_seam"
        if a.part=="uniform":return "garment_seam_review"
    if parts=={"body","face"} and "Neck" in names:return "neck_joint"
    if parts=={"body","uniform"} and any(k in names for k in ("Neck","Short sleeve","Shirt bodice","Armhole","Opaque underskirt")):
        return "garment_opening_review"
    return "interpart_review"


def main():
    path=Path(bpy.data.filepath).resolve(strict=True)
    assert path.suffix==".blend"
    dst=Path(sys.argv[sys.argv.index("--")+1]).resolve()
    if dst==path or dst.suffix.lower()!=".json":
        raise ValueError("Provide a separate JSON output path")
    digest=sha(path)
    scene=bpy.context.scene
    deps=bpy.context.evaluated_depsgraph_get()
    mm=scene.unit_settings.scale_length*1000
    objects=[Part(o,deps,mm) for o in sorted(scene.objects,key=lambda b:b.name) if o.type=="MESH"]
    if not objects:raise RuntimeError("No mesh objects")
    parts=defaultdict(list)
    for o in objects:parts[o.part].append(o)
    contacts=[]
    masks={}

    def surface(extras):
        key=tuple(sorted(extras))
        if key not in masks:
            verts=[]; faces=[]
            for o in objects:
                if o.part in REMOVABLE and o.part not in extras:continue
                if not (o.record["visible"] and o.record["renderable"]):continue
                faces.extend((o.tri+len(verts)).tolist())
                verts.extend(o.points.tolist())
            masks[key]=BVHTree.FromPolygons(verts,faces,all_triangles=True)
        return masks[key]

    for a in objects:
        cross=crossings(a,a)
        r,pts,lens=cross if cross else (dict(bvh_pairs=0,crossing_pairs=0,edge_or_unresolved_pairs=0),[],[])
        if len(pts):r["exposed_full"]=exposed(pts,lens,surface(REMOVABLE))
        a.record["self"]=r
        a.record["counts"].update(self_bvh_pairs=r["bvh_pairs"],self_crossing_pairs=r["crossing_pairs"])
    for a,b in itertools.combinations(objects,2):
        if any(a.box[0][i]>b.box[1][i]+.001 or b.box[0][i]>a.box[1][i]+.001 for i in range(3)):
            continue
        cross=crossings(a,b)
        if cross is None: continue
        r,pts,lens=cross
        kind=role(a,b)
        r.update(objects=[a.name,b.name],parts=sorted([a.part,b.part]),role=kind)
        if a.part!=b.part:
            r["exposed_full"]=exposed(pts,lens,surface(REMOVABLE))
            extras=set(REMOVABLE).intersection({a.part,b.part})
            r["minimal_layers"]=sorted(extras)
            r["exposed_minimal"]=exposed(pts,lens,surface(extras))
        contacts.append(r)

    def totals(items):
        count=Counter()
        mats=set()
        for o in items:
            count.update(o.record["counts"])
            mats.update(o.record["material_slots"])
        return {**count,"objects":len(items),"materials":len(mats-{None}),
                "bounds_mm":box(np.vstack([o.points for o in items]))}
    variants=[]
    for bits in itertools.product((False,True),repeat=3):
        toggles=dict(zip(REMOVABLE,bits))
        active=[o for o in objects if toggles.get(o.part,True)]
        if active:
            variants.append(dict(enabled=toggles,**{k:v for k,v in totals(active).items()
                if k in ("objects","triangles","materials","bounds_mm")}))
    switches={}
    for k in REMOVABLE:
        col=bpy.data.collections.get(k)
        expected={o.name for o in parts.get(k,[])}
        actual={o.name for o in col.all_objects if o.type=="MESH"} if col else set()
        linked=[o.name for o in parts.get(k,[]) if len(o.record["collections"])!=1]
        switches[k]={"separate_collection":bool(actual) and actual==expected and not linked,
                     "other_links":linked,"mismatched_members":sorted(actual^expected)}
    review=[i for i in contacts if i["role"]=="interpart_review"]
    between=[i for i in contacts if i["parts"][0]!=i["parts"][1]]
    contact_groups=defaultdict(Counter)
    for contact in contacts:
        key=" / ".join(contact["parts"])
        contact_groups[key].update(object_pairs=1,bvh_pairs=contact["bvh_pairs"],
                                   crossing_pairs=contact["crossing_pairs"])
        if "exposed_full" in contact:
            contact_groups[key].update(exposed_full_pairs=int(bool(contact["exposed_full"])),
                                       exposed_minimal_pairs=int(bool(contact["exposed_minimal"])))
    summary=totals(objects)
    summary.update(object_pairs_with_bvh_contact=len(contacts),
                   intrapart_contact_pairs=len(contacts)-len(between),
                   interpart_contact_pairs=len(between),
                   interpart_join_candidates=len(between)-len(review),
                   interpart_any_full_exposed_pairs=sum(bool(c["exposed_full"]) for c in between),
                   interpart_review_pairs=len(review),
                   interpart_full_exposed_pairs=sum(bool(c["exposed_full"]) for c in review),
                   armatures=sum(o.type=="ARMATURE" for o in scene.objects),
                   shape_key_meshes=sum(o.record["shape_keys"] for o in objects),
                   no_uv_meshes=sum(not o.record["uv_layers"] for o in objects))
    result={
        "source":path.name, "sha256":digest, "blender":bpy.app.version_string, "frame":scene.frame_current,
        "method":{
          "units":"world mm, degrees, zero-based evaluated geometry indices",
          "epsilon_mm":EPS,"area_epsilon_mm2":AREA,
          "self":"Nonadjacent BVH triangle overlaps within one mesh. Same polygon and shared vertex pairs excluded. Crossing requires both planes to cut interiors over a segment longer than epsilon. Touching, coplanar or ambiguous pairs retained separately.",
          "orientation":"Connected components by vertex. Signed volume is interpreted only for closed orientable components. It cannot rule out local folds or self-intersection.",
          "folded_face_candidates":"A tessellation triangle points away from its face area vector. Check for local buckling, concave or warped polygons before changing topology. Duplicate faces match rounded vertex positions within a mesh.",
          "visibility":"Potential exposure, not proof of visible penetration. At most 24 segment midpoints per pair, orthographic two-sided rays from 8 horizontal directions and top. Positive yaw views from +X. Minimal layers remove unneeded hat, coat and shawl. Hidden contacts may appear from other angles.",
          "limits":"No texture alpha, true distance of penetration, full containment, deliberate clearance, deformation or UV overlap test. Verify the eight assembly states and final views visually. Material counts are slot identities, not draw calls.",
          "roles":"Name-based triage only. Intended connections, trims and layered hair can intersect. Review every self-crossing and unexplained cross-part contact. No automatic visual pass."
        },
        "summary":summary,
        "contact_groups":dict(sorted(contact_groups.items())),
        "pieces":{k:totals(v) for k,v in sorted(parts.items())},
        "collections":switches,
        "visibility_combinations":variants,
        "objects":{o.name:o.record for o in objects},
        "contacts":sorted(contacts,key=lambda r:(r["role"]!="interpart_review",-r["crossing_pairs"])),
    }
    assert digest==sha(path),"Input blend changed during inspection"
    dst.parent.mkdir(parents=True,exist_ok=True)
    dst.write_text(json.dumps(result,ensure_ascii=False,indent=1,allow_nan=False)+"\n")
    print("AUDIT",json.dumps(summary))
    for ob in objects:
        r=ob.record
        if any(r["counts"][k] for k in ("self_bvh_pairs","inward","zero_volume","nonmanifold_edges","nonmanifold_vertices","degenerate_triangles","folded_face_candidates","duplicate_faces","winding","collapsed","missing_material_faces")):
            print("Inspect",ob.name,"self",r["self"]["crossing_pairs"],"/",r["self"]["bvh_pairs"],
                  "inward",r["counts"]["inward"],"nonmanifold",r["counts"]["nonmanifold_edges"],
                  "folded",r["counts"]["folded_face_candidates"])
    print("Saved",dst)

if __name__=="__main__":
    main()
