"""A02 Blender audit. Source snapshots are the immutable D02/C26B baselines from A01.
freeze_neck(me, ids) and freeze_locks(me, ids) each read a source mesh before its
patch and record only changed vertices plus one-ring corner and vertex normals.
snapshot(scene, output_path) verifies both sparse patches after opening A02.
"""
import hashlib
import json
from pathlib import Path

import numpy as np

BATCH = 131072
Q = Path(__file__).resolve().parent
HOST = 'C25B  |  红魔校服与腿靴'
HEAD = '04   D02   |   Editable head'
BASELINE = Q.parents[1]/'assembly01'/'qa'


def _source(kind):
    is_head = kind == 'locks'
    path = BASELINE/('source_head.json' if is_head else 'source_body.json')
    src = json.loads(path.read_text())
    obj = src['objects'][HEAD if is_head else HOST]
    return obj, src['meshes'][obj['mesh']]



def _hash(x):
    if not x.size:
        return hashlib.sha256().hexdigest()
    return hashlib.sha256(memoryview(np.ascontiguousarray(x)).cast("B")).hexdigest()


def _get(collection, key, n=1, dtype=np.float32):
    a = np.empty(len(collection) * n, dtype=dtype)
    if a.size:
        collection.foreach_get(key, a)
    return a if n == 1 else a.reshape(-1, n)


def _normals(coll, key):
    v = _get(coll, key, 3)
    q = np.einsum('ij,ij->i', v, v)
    return dict(sha256=_hash(v), n=len(v), bad=int(np.count_nonzero(~np.isfinite(q))),
                zero=int(np.count_nonzero(q == 0)),
                nonunit=int(np.count_nonzero((q > 0) & (np.abs(q - 1) > 0.002))))


def _raw_normals(me):
    a = me.attributes['custom_normal']
    field = next(k for k in ('value', 'vector') if hasattr(a.data[0], k))
    return _get(a.data, field, 2, np.int32)


def _neighborhood(me, ids):
    if not len(ids) or ids.min() < 0 or ids.max() >= len(me.vertices):
        raise ValueError('Expected non-empty absolute vertex indices on a D02 or C26B source mesh.')
    if len(me.loops) != 3 * len(me.polygons):
        raise ValueError('Source mesh must be triangulated.')
    mask = np.zeros(len(me.vertices), dtype=bool)
    mask[ids] = True
    loops = _get(me.loops, 'vertex_index', dtype=np.int32)
    f = loops.reshape(-1, 3)
    touched = np.flatnonzero(mask[f].any(axis=1))
    vertices = np.unique(f[touched])
    mask[vertices] = True
    corners = np.flatnonzero(mask[loops])
    return f[touched], touched, corners, vertices


def freeze_neck(me, vertex_ids, directory=Q):
    return _freeze(me, vertex_ids, Path(directory), 'neck')


def freeze_locks(me, vertex_ids, directory=Q):
    return _freeze(me, vertex_ids, Path(directory), 'locks')


def _freeze(me, vertex_ids, directory, kind):
    obj, old = _source(kind)
    ids = np.unique(np.asarray(vertex_ids, dtype=np.int32))
    xyz = _get(me.vertices, 'co', 3)
    if _hash(xyz) != old['xyz']:
        raise ValueError('The source '+kind+' mesh has already been edited.')
    faces, touched, corners, ring = _neighborhood(me, ids)
    codes = _raw_normals(me)
    if _hash(codes) != old['attributes']['custom_normal']['sha256']:
        raise ValueError('Raw custom normals differ before source patch.')
    raw = codes[corners].astype('<i2')
    del codes
    decoded = _get(me.corner_normals, 'vector', 3)
    if _hash(decoded) != old['corner_normals']['sha256']:
        raise ValueError('Evaluated corner normals differ before source patch.')
    vertex_normals = _get(me.vertices, 'normal',3)
    if _hash(vertex_normals) != old['vertex_normals']['sha256']:
        raise ValueError('Evaluated vertex normals differ before source patch.')
    # Normals are stable but large. Keep source values for the one-ring only.
    # Jointly hashing restored and unchanged values ties both to source baselines.
    np.savez_compressed(directory/(kind+'_original.npz'), ids=ids, xyz=xyz[ids],
                        raw=raw, decoded=decoded[corners], vertex_normals=vertex_normals[ring])
    print('QA baseline',kind,len(ids),'vertices',len(faces),'faces',len(corners),'corners',flush=True)


def _lock_domain(me, v, ids, touched):
    """Independent boundary check in D02 *source* space on the reopened mesh.
    Weld identical local positions solely for connectivity. Below z=.405 the two
    tips belong to distinct components, prior to their junction with the bob.
    """
    loops = _get(me.loops, 'vertex_index', dtype=np.int32).reshape(-1,3)
    select = v[:,2] < .405
    ff = loops[select[loops].all(1)]
    del loops
    vertices = np.flatnonzero(select)
    coords = np.ascontiguousarray(v[vertices])
    coords[coords == 0] = 0
    keys = coords.view('V12').ravel()
    _, inverse = np.unique(keys, return_inverse=True)
    labels = np.full(len(v), -1, np.int32)
    labels[vertices] = inverse
    # Connected components by minimum-label hooking and pointer compression.
    merged = labels[ff]
    links = np.arange(int(inverse.max())+1,dtype=np.int32)
    for _ in range(100):
        q = links[merged]
        m = np.min(q,axis=1)
        diff = q != m[:,None]
        if not diff.any():
            break
        rows,cols = np.nonzero(diff)
        np.minimum.at(links,q[rows,cols],m[rows])
        for _ in range(40):
            p = links[links]
            if np.array_equal(p,links):
                break
            links = p
    else:
        raise ArithmeticError('Head component extraction did not converge.')
    labels[vertices] = links[inverse]
    tips = [np.where(sign*v[:,1]>0,v[:,2],np.inf).argmin() for sign in (-1,1)]
    roots = labels[tips]
    counts = [int(np.count_nonzero(labels[ids]==r)) for r in roots]
    domain = np.isin(labels,roots) & (v[:,2]<.400)
    q = dict(source_tip_indices=[int(i) for i in tips], tip_components_separate=bool(roots[0]!=roots[1]),
             source_z_limit=.400, total_eligible=int(domain.sum()), outside_lock_vertices=int((~domain[ids]).sum()),
             changed_by_side_R_L=counts)
    del ff, vertices, coords, inverse, merged
    # A second, independent test samples the original D02 packed hair mask.
    uv = _get(me.uv_layers.active.uv,'vector',2).reshape(-1,3,2)[touched].mean(1)
    region = next(n.image for n in me.materials[0].node_tree.nodes
                  if n.type=='TEX_IMAGE' and n.image and 'Regions' in n.image.name)
    pixels = np.empty((region.size[1],region.size[0],4),dtype='f')
    region.pixels.foreach_get(pixels.ravel())
    u,w = np.floor(uv*list(region.size)).astype(np.int32).T
    red = pixels[w%region.size[1],u%region.size[0],0]
    q.update(uv_affected_faces=len(touched), uv_non_hair_faces=int((red<=.5).sum()),
             minimum_mask_red=float(red.min()), source_image=region.name)
    return q


def _neck_profile(v, faces, mat):
    """Sagittal Y=0 intersections, not a projection of head or hair.
    Compare C26B, A01 and reopened A02 at identical world heights.
    """
    pts = v[faces].astype('d') @ mat[:3,:3].T + mat[:3,3]
    edge_a = pts
    edge_b = pts[:,[1,2,0]]
    cut = (edge_a[:,:,1] < 0) != (edge_b[:,:,1] < 0)
    a,b = edge_a[cut],edge_b[cut]
    t = -a[:,1] / (b[:,1] - a[:,1])
    xz = (a+t[:,None]*(b-a))[:,[0,2]].reshape(-1,2,2)
    s0,s1 = xz[:,0],xz[:,1]
    zs = np.linspace(.9415,.954,26)
    rows = []
    for z in zs:
        hit = (s0[:,1] < z) != (s1[:,1] < z)
        qa,qb = s0[hit],s1[hit]
        x = qa[:,0]+(z-qa[:,1])*(qb[:,0]-qa[:,0])/(qb[:,1]-qa[:,1])
        if not len(x):
            return dict(unmeasurable_z=float(z))
        rows.append([float(z),float(x.min()),float(x.max()),float((x.min()+x.max())*.5)])
    d = np.array(rows)[:,1:]
    angle = np.rad2deg(np.arctan((d[-1]-d[0])/(zs[-1]-zs[0])))
    depth = d[:,1]-d[:,0]
    return dict(columns=['z','posterior_x','anterior_x','center_x'],samples=rows,
                chord_deg_from_vertical=dict(zip(('posterior','anterior','center'),angle.tolist())),
                depth_min_max=[float(depth.min()),float(depth.max())])


def _patch_diff(me, directory, kind):
    obj, old = _source(kind)
    mat = np.array(obj['matrix'])
    patch = np.load(directory/(kind+'_original.npz'), allow_pickle=False)
    ids = patch['ids']
    f, touched, corners, ring = _neighborhood(me, ids)
    v = _get(me.vertices, 'co', 3)
    def bounds(q):
        w = q @ mat[:3,:3].T + mat[:3,3]
        return [w.min(0).tolist(), w.max(0).tolist()]
    def normal(q):
        a,b,c = q[f].astype(np.float64).transpose(1,0,2)
        return np.cross(b-a,c-a)
    n1 = normal(v)
    moved = v[ids].copy()
    patch_path = directory.parent/'research'/kind/'patch.npz'
    target = np.load(patch_path, allow_pickle=False)
    target_digest = hashlib.sha256(patch_path.read_bytes()).hexdigest()
    order = np.argsort(target['ids'])
    if not np.array_equal(ids, target['ids'][order]):
        raise ValueError('Reopened vertex set differs from collision-tested patch.')
    delta = float(np.abs(moved - target['co'][order]).max())
    world = moved @ mat[:3,:3].T + mat[:3,3]
    delta_world = float(np.abs(world - target['v'][order]).max())
    v[ids] = patch['xyz']
    xyz_ok = _hash(v) == old['xyz']
    displacement = np.linalg.norm(moved - v[ids], axis=1)
    n0 = normal(v)
    l0 = np.linalg.norm(n0, axis=1)
    l1 = np.linalg.norm(n1, axis=1)
    dot = np.einsum('ij,ij->i', n1, n0)
    good = l0 > 0
    ratio = l1[good]/l0[good]
    signed = dot[good] / l0[good]**2
    codes = _raw_normals(me)
    changed = int(np.count_nonzero(np.any(codes[corners] != patch['raw'], axis=1)))
    codes[corners] = patch['raw']
    raw_ok = _hash(codes) == old['attributes']['custom_normal']['sha256']
    del codes
    vec = _get(me.corner_normals, 'vector', 3)
    current = vec[corners].copy()
    vec[corners] = patch['decoded']
    decoded_ok = _hash(vec) == old['corner_normals']['sha256']
    del vec
    lengths = np.linalg.norm(current, axis=1)
    del current
    vn = _get(me.vertices,'normal',3)
    vn[ring] = patch['vertex_normals']
    vertex_normal_ok = _hash(vn) == old['vertex_normals']['sha256']
    del vn
    domain = _lock_domain(me,v,ids,touched) if kind=='locks' else {}
    if kind=='locks':
        domain.update(minimum_source_abs_y=float(np.abs(v[ids,1]).min()),
                      moved_tip_displacement=[float(np.linalg.norm(moved[np.searchsorted(ids,t)]-v[t]))
                                              if t in ids else 0.0 for t in domain['source_tip_indices']])
    face_materials = _get(me.polygons, 'material_index', dtype=np.int32)
    matidx = np.unique(face_materials[touched])
    added = {}
    extra = [a for a in me.attributes if not a.name.startswith('.') and
             a.name not in old['uv'] and a.name not in old['attributes'] and
             a.name not in ('position','material_index')]
    if kind=='neck':
        indices = _get(me.loops,'vertex_index',dtype=np.int32).reshape(-1,3)
        pure = indices[face_materials==22]
        assembled = v.copy()
        assembled[ids] = moved
        domain = {k:_neck_profile(q,pure,mat) for k,q in [('C26B',v),('A02',assembled)]}
        with np.load(BASELINE.parent/'research/neck/patch.npz',allow_pickle=False) as legacy:
            old_assembly = v.copy()
            old_assembly[legacy['ids']] = legacy['co']
            domain['A01'] = _neck_profile(old_assembly,pure,mat)
        del indices, assembled, pure, old_assembly
    if extra:
        indices = _get(me.loops,'vertex_index',dtype=np.int32).reshape(-1,3)
        assembled = v.copy()
        assembled[ids] = moved
        neck_points = np.zeros(len(v),dtype=bool)
        neck_points[indices[face_materials == 22]] = True
        if kind=='neck':
            neck_points[indices[face_materials != 22]] = False
        for attr in extra:
            info = dict(domain=attr.domain,type=attr.data_type)
            if attr.domain == 'POINT' and attr.data_type in ('FLOAT','FLOAT_COLOR','FLOAT_VECTOR'):
                key,n = {'FLOAT': ('value',1), 'FLOAT_COLOR': ('color',4),
                         'FLOAT_VECTOR':('vector',3)}[attr.data_type]
                values = _get(attr.data,key,n)
                used = np.any(values.reshape(len(v),n) != 0,axis=1)
                info.update(sha256=_hash(values), finite=bool(np.isfinite(values).all()),
                            value_range=[float(values.min()),float(values.max())],
                            used_vertices=int(used.sum()),outside_neck=int((used & ~neck_points).sum()),
                            bounds=bounds(assembled[used]) if used.any() else None)
            added[attr.name] = info
    return dict(ids_sha256=_hash(ids), vertices_permitted=len(ids), domain=domain,
                patch_sha256=target_digest, touched_faces_sha256=_hash(touched.astype('i4')),
                outside_vertex_normals_exact=vertex_normal_ok, ring_vertices=len(ring),
                vertices_changed=int((displacement > 0).sum()), faces_touched=len(f),
                patch_max_local_error=delta, patch_max_world_error=delta_world,
                material_slots=[int(i) for i in matidx], materials=[me.materials[int(i)].name for i in matidx],
                bounds_old=bounds(v[ids]), bounds_new=bounds(moved),
                max_displacement=float(displacement.max()),
                raw_normal_changed=changed, corner_neighborhood_size=len(corners), added=added,
                outside_xyz_exact=xyz_ok, outside_raw_normals_exact=raw_ok,
                outside_decoded_normals_exact=decoded_ok,
                nonfinite_normals=int((~np.isfinite(lengths)).sum()),
                zero_normals=int((lengths==0).sum()),
                nonunit_normals=int((np.abs(lengths**2-1)>0.002).sum()),
                unsigned_area_ratio=[float(ratio.min()), float(ratio.max())],
                signed_area_ratio=[float(signed.min()), float(signed.max())],
                degenerate_before=int((l0 == 0).sum()), degenerate_after=int((l1 == 0).sum()),
                reversed_or_collapsed=int((signed<=0).sum()))


def _graph(tree, images, stack=()):
    if not tree or tree.name in stack:
        return None
    def scalar(x):
        if x is None or isinstance(x, (str, float, int, bool)):
            return x
        if hasattr(x, 'name'):
            return x.name
        try:
            return [scalar(t) for t in x]
        except TypeError:
            return type(x).__name__
    def sockets(seq):
        return [(s.identifier, scalar(getattr(s, 'default_value', None))) for s in seq]
    result = {}
    for n in tree.nodes:
        node = dict(type=n.bl_idname, mute=n.mute, inputs=sockets(n.inputs), outputs=sockets(n.outputs))
        for key in ('blend_type', 'operation', 'data_type', 'factor_mode', 'clamp_factor',
                    'clamp_result', 'use_clamp', 'distribution', 'interpolation', 'extension',
                    'projection', 'attribute_name', 'attribute_type', 'uv_map', 'space',
                    'target', 'vector_type', 'convert_from', 'convert_to', 'is_active_output'):
            if hasattr(n, key):
                node[key] = scalar(getattr(n, key))
        if hasattr(n, 'image'):
            node['image'] = n.image.name if n.image else None
            if n.image:
                images.add(n.image.name)
        if getattr(n, 'color_ramp', None) is not None:
            r = n.color_ramp
            node['ramp'] = [r.interpolation, r.color_mode, r.hue_interpolation,
                            [[x.position, list(x.color)] for x in r.elements]]
        if n.type == 'GROUP':
            node['group'] = _graph(n.node_tree, images, stack + (tree.name,))
        result[n.name] = node
    links = sorted((l.from_node.name, l.from_socket.identifier, l.to_node.name,
                    l.to_socket.identifier, l.is_muted) for l in tree.links)
    return hashlib.sha256(json.dumps([result, links], sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def _material(mat):
    images = set()
    graph = _graph(mat.node_tree, images)
    return dict(graph=graph, images=sorted(images), linked=bool(mat.library),
                color=list(mat.diffuse_color), roughness=mat.roughness, metallic=mat.metallic)


def _mesh(me):
    v = _get(me.vertices, "co", 3)
    r = dict(vertices=len(v), edges=len(me.edges), faces=len(me.polygons), loops=len(me.loops),
             xyz=_hash(v), finite=bool(np.isfinite(v).all()), custom_normals=me.has_custom_normals,
             shape_keys=list(me.shape_keys.key_blocks.keys()) if me.shape_keys else [],
             local_bounds=[v.min(0).tolist(), v.max(0).tolist()] if len(v) else None)
    r['edge_vertices'] = _hash(_get(me.edges, 'vertices', 2, np.int32))
    r['loop_vertices'] = _hash(_get(me.loops, 'vertex_index', dtype=np.int32))
    r['loop_starts'] = _hash(_get(me.polygons, 'loop_start', dtype=np.int32))
    r['smooth'] = _hash(_get(me.polygons, 'use_smooth', dtype=np.bool_))
    ids = _get(me.polygons, 'material_index', dtype=np.int32)
    r['material_indices'] = _hash(ids)
    r['material_histogram'] = np.bincount(ids).tolist()
    del ids
    r['vertex_normals'] = _normals(me.vertices, 'normal')
    r['corner_normals'] = _normals(me.corner_normals, 'vector')
    r['uv'] = {}
    for u in me.uv_layers:
        uv = _get(u.uv, 'vector', 2) if hasattr(u, 'uv') else _get(u.data, 'uv', 2)
        r['uv'][u.name] = dict(sha256=_hash(uv), finite=bool(np.isfinite(uv).all()),
                              count=len(uv), active_render=u.active_render)
        del uv
    r['attributes'] = {}
    for a in me.attributes:
        if a.name.startswith('.') or a.name in r['uv'] or a.name in ('position', 'material_index'):
            continue
        spec = {'FLOAT': ('value', 1), 'FLOAT_VECTOR': ('vector', 3), 'FLOAT_COLOR': ('color', 4),
                'BYTE_COLOR': ('color_srgb', 4), 'FLOAT2': ('vector', 2),
                'INT': ('value', 1, np.int32), 'BOOLEAN': ('value', 1, np.bool_)}.get(a.data_type)
        if a.data_type == 'INT16_2D' and len(a.data):
            field = next((k for k in ('value', 'vector') if hasattr(a.data[0], k)), None)
            if field:
                spec = (field, 2, np.int32)
        item = dict(type=a.data_type, domain=a.domain, n=len(a.data))
        if spec:
            try:
                item['sha256'] = _hash(_get(a.data, *spec))
            except (AttributeError, RuntimeError, TypeError) as e:
                item['unread'] = str(e)
        r['attributes'][a.name] = item
    if len(me.loops) == 3 * len(me.polygons):
        f = _get(me.loops, 'vertex_index', dtype=np.int32).reshape(-1, 3)
    else:
        me.calc_loop_triangles()
        f = _get(me.loop_triangles, 'vertices', 3, np.int32)
    r['triangles'] = len(f)
    r['triangle_indices'] = _hash(f)
    r['invalid_indices'] = int(np.count_nonzero((f < 0) | (f >= len(v))))
    if r['invalid_indices']:
        raise ValueError('Invalid triangle indices in ' + me.name)
    zero_ids, near, bad = [], 0, 0
    for i in range(0, len(f), BATCH):
        xyz = v[f[i:i+BATCH]].astype(np.float64)
        ab = xyz[:,1] - xyz[:,0]
        ac = xyz[:,2] - xyz[:,0]
        c = np.cross(ab, ac)
        q = np.einsum('ij,ij->i', c, c)
        zero_ids.extend((i + np.flatnonzero(q == 0)).tolist())
        near += int(np.count_nonzero((q > 0) & (q < 4e-28)))
        bad += int(np.count_nonzero(~np.isfinite(q)))
    r.update(zero_area_ids=zero_ids, zero_area=len(zero_ids), area_below_1e_14_nonzero=near,
             nonfinite_area=bad)
    return r, v, f


def _position(v, f, matrix, me, mats):
    if not len(v):
        return {}
    m = np.array(matrix, dtype=np.float64)
    lo = np.full(3, np.inf)
    hi = -lo
    on_floor = np.empty(len(v), dtype=np.bool_)
    exact = np.empty(len(v), dtype=np.bool_)
    y_positive = np.empty(len(v), dtype=np.bool_)
    frozen = hashlib.sha256()
    frozen_ids = hashlib.sha256()
    n_frozen = 0
    for i in range(0, len(v), BATCH):
        vi = v[i:i+BATCH]
        world = np.einsum('ij,kj->ik', vi, m[:3,:3]) + m[:3,3]
        lo, hi = np.minimum(lo, world.min(0)), np.maximum(hi, world.max(0))
        on_floor[i:i+BATCH] = np.abs(world[:,2]) <= 1e-7
        exact[i:i+BATCH] = world[:,2] == 0
        y_positive[i:i+BATCH] = world[:,1] > 0
        mask = world[:,2] < 0.76
        n_frozen += int(mask.sum())
        frozen.update(vi[mask])
        frozen_ids.update((np.flatnonzero(mask) + i).astype('<i4'))
    contact = [0, 0]
    exact_contact = [0, 0]
    if on_floor.any():
        for i in range(0, len(f), BATCH):
            fi = f[i:i+BATCH]
            sel = fi[np.all(on_floor[fi], axis=1)]
            if len(sel):
                sides = y_positive[sel]
                contact[0] += int(np.count_nonzero(np.all(~sides, axis=1)))
                contact[1] += int(np.count_nonzero(np.all(sides, axis=1)))
                sides = sides[np.all(exact[sel], axis=1)]
                exact_contact[0] += int(np.count_nonzero(np.all(~sides, axis=1)))
                exact_contact[1] += int(np.count_nonzero(np.all(sides, axis=1)))
    sides = {}
    for k, mat in enumerate(mats):
        if not mat or not mat.name.endswith(('| wrap', '| stocking')):
            continue
        ids = _get(me.polygons if len(me.polygons) == len(f) else me.loop_triangles,
                   'material_index', dtype=np.int32)
        if (ids == k).any():
            points = v[np.unique(f[ids == k])]
            y = np.einsum('ij,j->i', points, m[1,:3]) + m[1,3]
            sides[mat.name.rsplit('| ', 1)[-1]] = [float(y.min()), float(y.mean()), float(y.max())]
        del ids
    return dict(bounds=[lo.tolist(), hi.tolist()], ground_triangles_right_left=contact,
                z0_exact_triangles_right_left=exact_contact,
                leg_material_min_mean_max_y=sides,
                below_world_z_076=dict(n=n_frozen, xyz=frozen.hexdigest(), ids=frozen_ids.hexdigest()))


def _proportions(v, matrix):
    # Select the central, anterior jaw in D02 local space before transforming it.
    # Side locks reach below the jaw, so the lower bounding box cannot define H.
    m = np.array(matrix, dtype=np.float64)
    jaw = v[(v[:,0] > 0.16) & (np.abs(v[:,1]) < 0.032)]
    intrinsic = float(v[:,2].max()) - float(jaw[:,2].min())
    H = np.linalg.norm(m[:3,2]) * intrinsic
    z = np.einsum('ij,j->i', v, m[2,:3]) + m[2,3]
    chin = float((jaw @ m[2,:3]).min() + m[2,3])
    crown = float(z.max())
    return dict(source_H=intrinsic, scaled_H=float(H), jaw_chin=chin, crown=crown,
                projection_H=crown-chin, bottom_including_hair=float(z.min()))


def snapshot(scene, path, objects=None):
    """Audit a fully loaded scene without modifying its meshes, materials, frames or paths."""
    import bpy
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    objects = [o for o in (scene.objects if objects is None else objects) if o.type == 'MESH']
    meshes, entries, materials, images = {}, {}, {}, {}
    for name in sorted({ob.data.name for ob in objects}):
        group = [ob for ob in objects if ob.data.name == name]
        me = group[0].data
        meshes[name], v, f = _mesh(me)
        for o in group:
            m = [list(row) for row in o.matrix_world]
            mats = [slot.material for slot in o.material_slots]
            entries[o.name] = dict(
                mesh=name, matrix=m, visible_render=not o.hide_render, linked=bool(o.library or me.library),
                slots=[a.name if a else None for a in mats],
                modifiers=[[x.name, x.type, x.show_render] for x in o.modifiers],
                **_position(v, f, m, me, mats))
            for mat in mats:
                if mat and mat.name not in materials:
                    materials[mat.name] = _material(mat)
            if len(v) == 2477769 and path.name == 'reopened.json':
                entries[o.name]['proportions'] = _proportions(v, m)
        del v, f
    used = {im for mat in materials.values() for im in mat['images']}
    for im in bpy.data.images:
        packed = im.packed_file
        if packed is None and im.name not in used:
            continue
        images[im.name] = dict(packed=packed is not None, linked=bool(im.library),
                               size=list(im.size), colorspace=im.colorspace_settings.name,
                               bytes=packed.size if packed else 0,
                               sha256=hashlib.sha256(packed.data).hexdigest() if packed else None,
                               referenced=im.name in used)
    summary = dict(mesh_objects=len(entries), unique_meshes=len(meshes),
                   materials=len(materials), packed=sum(int(x['packed']) for x in images.values()),
                   triangles=sum(meshes[o['mesh']]['triangles'] for o in entries.values()),
                   vertices=sum(meshes[o['mesh']]['vertices'] for o in entries.values()),
                   zero_area=sum(meshes[o['mesh']]['zero_area'] for o in entries.values()))
    result = dict(version=bpy.app.version_string, file=Path(bpy.data.filepath).name,
                  scene=scene.name, frame=scene.frame_current,
                  engine=scene.render.engine, view=scene.view_settings.view_transform,
                  exposure=scene.view_settings.exposure, gamma=scene.view_settings.gamma,
                  camera=scene.camera.name if scene.camera else None,
                  summary=summary, objects=entries, meshes=meshes, materials=materials, images=images)
    if path.name == 'reopened.json' and (path.parent/'neck_original.npz').is_file():
        result['neck'] = _patch_diff(scene.objects[HOST].data, path.parent, 'neck')
        head_object = next(o for o in objects if len(o.data.vertices)==2477769)
        result['locks'] = _patch_diff(head_object.data, path.parent, 'locks')
        attribute = next((k for k in result['neck']['added'] if k.endswith('Jaw continuity')),None)
        if attribute in result['neck']['added']:
            nodes = bpy.data.node_groups['C26B · neck'].nodes
            mask = nodes.get(attribute)
            socket = nodes['Complexion · Soft fit end'].inputs[0]
            result['neck']['jaw_mask_connected'] = bool(
                mask and mask.type == 'ATTRIBUTE' and mask.attribute_name == attribute and
                len(socket.links) == 1 and socket.links[0].from_socket == mask.outputs[2])
            upper = nodes.get('A02 · Ear transition')
            palette = nodes.get('A02 · Matched skin')
            if upper and palette:
                def linked(pin, node, index):
                    return len(pin.links)==1 and pin.links[0].from_socket==node.outputs[index]
                result['neck']['upper'] = dict(
                    interpolation=upper.interpolation_type,
                    band=[float(upper.inputs[i].default_value) for i in (1,2)],
                    tint=[float(c) for c in palette.inputs[2].default_value[:3]],
                    connected=bool(linked(upper.inputs[0],nodes['Complexion · Neck end'],2) and
                                   linked(palette.inputs[0],upper,0) and
                                   linked(nodes['Complexion · Soft fit end'].inputs[2],palette,0)))
        print('QA neck and locks', [(q,result[q]['vertices_changed'],result[q]['outside_xyz_exact'])
                                    for q in ('neck','locks')],flush=True)
    if path.name == 'reopened.json':
        meshes_in_main = {o.as_pointer() for o in scene.objects if o.type == 'MESH'}
        result['scenes'] = {
            s.name: dict(
                meshes=len([o for o in s.objects if o.type == 'MESH']),
                same_mesh_objects=meshes_in_main == {o.as_pointer() for o in s.objects if o.type == 'MESH'},
                engine=s.render.engine, world=s.world.name if s.world else None,
                lights=sorted(o.name for o in s.objects if o.type=='LIGHT'),
                camera_count=sum(o.type=='CAMERA' for o in s.objects),
                markers={str(m.frame):m.camera.name for m in s.timeline_markers if m.camera},
                view=[s.view_settings.view_transform,s.view_settings.look,s.view_settings.exposure,s.view_settings.gamma],
                material_override=(s.view_layers[0].material_override.name
                                   if s.view_layers[0].material_override else None))
            for s in bpy.data.scenes}
        result['cameras'] = {o.name:dict(m=[list(row) for row in o.matrix_world],
                                           scale=o.data.ortho_scale, type=o.data.type,
                                           shift=[o.data.shift_x,o.data.shift_y])
                             for o in scene.objects if o.type == 'CAMERA'}
        result['markers'] = {str(m.frame):m.camera.name for m in scene.timeline_markers if m.camera}
    path.write_text(json.dumps(result, indent=2, ensure_ascii=False, sort_keys=True, allow_nan=False)+'\n')
    print('QA snapshot', path.name, summary, flush=True)
    return result
