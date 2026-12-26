"""Blender-side, read-only A03 audit. Only the main process invokes this.
Before material edits use capture_rig(scene, '.../qa/source_rig.json') on A02.
After a fresh A03 load use snapshot(scene, '.../qa/reopened.json').
The mesh, position, graph and packed-image fingerprints retain A02's encoding.
The A02 skin and hair baselines are now final and must match in full.
"""
import hashlib
import json
from pathlib import Path

import numpy as np

BATCH = 131072
Q = Path(__file__).resolve().parent
HOST = 'C25B  |  红魔校服与腿靴'
HEAD = '04   D02   |   Editable head'

A = Q.parent
BASE = A.parent / 'assembly02'
REFERENCE = BASE / 'qa/reopened.json'
REFERENCE_HASH = '6a1e75c4dccd90df6d644ad9dbc5861524b948c583742fce98a1296b6cf1be4e'
SOURCE_HASH = '4249b718d52036bb49fc7deaa69f0f5ab7eb474cf8301048f7f2b5dd1133992f'


def _reference():
    b = REFERENCE.read_bytes()
    if hashlib.sha256(b).hexdigest() != REFERENCE_HASH:
        raise ValueError("A02 QA baseline digest differs from its delivery.")
    return json.loads(b)


def _digest(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def _write(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True, allow_nan=False)+'\n')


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


def _graph(tree, images, stack=(), *, detailed=False):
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
            node['group'] = _graph(n.node_tree, images, stack + (tree.name,), detailed=detailed)
        if detailed:
            for key in ('interpolation_type','clamp','component','invert','mode','target',
                        'distribution','gradient_type','noise_dimensions','normalize','feature',
                        'distance','axis','inside','only_local','use_local','samples','use_clamp',
                        'direction_type','transform_space','rotation_type','space','convert_to',
                        'use_pixel_size','use_smooth','use_world_space'):
                if hasattr(n,key):
                    node[key] = scalar(getattr(n,key))
            if n.type == 'GROUP' and n.node_tree:
                node['group_name'] = n.node_tree.name
        result[n.name] = node
    links = sorted((l.from_node.name, l.from_socket.identifier, l.to_node.name,
                    l.to_socket.identifier, l.is_muted) for l in tree.links)
    return hashlib.sha256(json.dumps([result, links], sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def _material(mat):
    images = set()
    graph = _graph(mat.node_tree, images)
    return dict(graph=graph, images=sorted(images), linked=bool(mat.library),
                color=list(mat.diffuse_color), roughness=mat.roughness, metallic=mat.metallic)


def _materials(scene):
    return {slot.material.name: slot.material for ob in scene.objects if ob.type == 'MESH'
            for slot in ob.material_slots if slot.material}


def changed_materials(scene):
    """Candidate names for author review. Never write or infer the allowed edit list."""
    before = _reference()['materials']
    after = {k:_material(v) for k,v in _materials(scene).items()}
    return sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))


def _fields(item, text):
    if item is None:
        return None
    def scalar(v):
        if v is None or isinstance(v,(int,float,str,bool)):
            return v
        if hasattr(v, 'name'):
            return v.name
        return [scalar(p) for p in v]
    return {k:scalar(getattr(item,k)) for k in text.split() if hasattr(item,k)}


def _ao_summary(tree):
    """Fingerprint AO nodes, immediate thresholding, and paths downstream to output.
    An unrelated link carrying the base dye into the same mixer is not an AO link.
    """
    scopes = {}
    visited = set()
    count = 0
    def trace(group, key):
        nonlocal count
        if group is None or group.as_pointer() in visited:
            return
        visited.add(group.as_pointer())
        links = list(group.links)
        seeds = {n.name for n in group.nodes if n.type=='AMBIENT_OCCLUSION'}
        for n in group.nodes:
            if n.type=='GROUP' and n.node_tree:
                trace(n.node_tree,n.node_tree.name)
        if not seeds:
            return
        count += len(seeds)
        active = seeds.copy()
        direct = {l.to_node.name for l in links if l.from_node.name in seeds}
        while True:
            later = {l.to_node.name for l in links if l.from_node.name in active}
            if later.issubset(active):
                break
            active.update(later)
        nodes = {}
        for n in group.nodes:
            if n.name not in active:
                continue
            item = _fields(n,'bl_idname mute')
            if n.name in seeds | direct:
                item.update(_fields(n,'samples inside only_local use_local use_inside operation '
                                      'clamp data_type interpolation_type blend_type use_clamp'))
                item['defaults'] = {s.identifier:_fields(s,'default_value') for s in n.inputs
                                    if not s.is_linked and hasattr(s,'default_value')}
            nodes[n.name] = item
        edges = sorted((l.from_node.name,l.from_socket.identifier,l.to_node.name,
                        l.to_socket.identifier,l.is_muted) for l in links
                       if l.from_node.name in active or l.to_node.name in seeds)
        scopes[key] = dict(nodes=nodes,edges=edges)
    trace(tree,'material')
    digest = hashlib.sha256(json.dumps(scopes,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
    return dict(count=count,sha256=digest)


def _tree_details(tree):
    result = {'groups':set(), 'attributes':set(), 'references':set()}
    def visit(group, visited):
        if group is None or group.as_pointer() in visited:
            return
        visited.add(group.as_pointer())
        for n in group.nodes:
            if n.type == 'GROUP' and n.node_tree:
                result['groups'].add(n.node_tree.name)
                visit(n.node_tree,visited)
            if n.type == 'ATTRIBUTE' and n.attribute_name:
                result['attributes'].add(n.attribute_name)
            if n.type in ('TEX_IMAGE','TEX_ENVIRONMENT') and n.image:
                result['references'].add(n.image.name)
    visit(tree,set())
    return dict(graph=_graph(tree,set(),detailed=True),ao=_ao_summary(tree),
                **{k:sorted(v) for k,v in result.items()})


def _visibility(o):
    return _fields(o, 'hide_render visible_camera visible_diffuse visible_glossy '
                      'visible_transmission visible_volume_scatter visible_shadow '
                      'is_shadow_catcher is_holdout')


def _light(o):
    l = o.data
    return dict(matrix=[list(row) for row in o.matrix_world],
                visibility=_visibility(o),
                light=_fields(l,'name type shape energy size size_y spread normalize '
                              'color use_shadow use_temperature temperature shadow_soft_size '
                              'exposure diffuse_factor specular_factor volume_factor '
                              'angle spot_size spot_blend use_custom_distance cutoff_distance'),
                cycles=_fields(getattr(l,'cycles',None),'cast_shadow use_multiple_importance_sampling '
                              'max_bounces is_portal use_caustics sampling_method'),
                nodes=_tree_details(getattr(l,'node_tree',None)))


def _scene_settings(s):
    layers = {}
    for layer in s.view_layers:
        mat = layer.material_override
        layers[layer.name] = dict(override=mat.name if mat else None,
                                  graph=_tree_details(mat.node_tree) if mat else None,
                                  settings=_fields(layer,'use use_pass_shadow_catcher '
                                                   'use_pass_ambient_occlusion samples'))
    return dict(
        frame_range=[s.frame_start,s.frame_end], camera=s.camera.name if s.camera else None,
        render=_fields(s.render,'engine film_transparent resolution_x resolution_y '
                          'resolution_percentage pixel_aspect_x pixel_aspect_y '
                          'use_border use_crop_to_border use_compositing use_sequencer '
                          'use_motion_blur use_simplify dither_intensity'),
        output=_fields(s.render.image_settings,'file_format color_mode color_depth color_management'),
        cycles=_fields(s.cycles,'samples use_adaptive_sampling adaptive_min_samples '
                            'adaptive_threshold max_bounces diffuse_bounces glossy_bounces '
                            'transmission_bounces transparent_max_bounces volume_bounces '
                            'sample_clamp_direct sample_clamp_indirect use_denoising '
                            'denoiser denoising_input_passes denoising_prefilter '
                            'use_animated_seed seed use_guiding blur_glossy '
                            'caustics_reflective caustics_refractive'),
        display=_fields(s.display_settings,'display_device'),
        color=_fields(s.view_settings,'view_transform look exposure gamma use_curve_mapping '
                                         'use_white_balance white_balance_temperature white_balance_tint'),
        world=_fields(s.world,'name color'),
        world_tree=_tree_details(s.world.node_tree) if s.world else None,
        lights={o.name:_light(o) for o in s.objects if o.type=='LIGHT'},
        view_layers=layers,
        members=sorted([o.name,o.type] for o in s.objects),
        compositor=_tree_details(getattr(s,'compositing_node_group',None)))


def _rig(scene):
    import bpy
    return dict(
        libraries=len(bpy.data.libraries),
        scenes={s.name[:2]:_scene_settings(s) for s in bpy.data.scenes},
        visibility={o.name:_visibility(o) for o in scene.objects if o.type=='MESH'},
        mesh_settings={o.name:dict(uv_active=o.data.uv_layers.active.name if o.data.uv_layers.active else None,
                                   locked=[list(o.lock_location),list(o.lock_rotation),list(o.lock_scale)],
                                   parent=o.parent.name if o.parent else None)
                       for o in scene.objects if o.type=='MESH'},
        camera_settings={o.name:dict(lens=_fields(o.data,'type clip_start clip_end lens '
                                                   'sensor_fit sensor_width sensor_height'),
                                    dof=_fields(o.data.dof,'use_dof focus_distance focus_object '
                                                'aperture_fstop'),width=o.get('width'),height=o.get('height'))
                         for o in scene.objects if o.type=='CAMERA'},
        camera_ids={o.name:o.get('A02_id' if 'A02' in scene.name else 'A03_id')
                    for o in scene.objects if o.type=='CAMERA'},
        materials={name:_tree_details(mat.node_tree) for name,mat in _materials(scene).items()})


def capture_rig(scene, path=Q/'source_rig.json'):
    """Run just after A02 opens, before any render, node, lighting or geometry edits."""
    import bpy
    model = Path(bpy.data.filepath)
    if model.resolve() != (BASE/'model/Megumin_School_A02.blend').resolve() or _digest(model)!=SOURCE_HASH:
        raise ValueError('Expected the authorized A02 model as the comparison source.')
    old = _reference()
    if scene.name != old['scene'] or scene.frame_current != 1:
        raise ValueError('Open the A02 main scene at frame 1 before capture_rig().')
    rig = _rig(scene)
    result = dict(file=model.name, sha256=SOURCE_HASH, version=bpy.app.version_string,
                  scene=scene.name, frame=scene.frame_current, rig=rig)
    _write(path,result)
    print('QA source rig', len(rig['materials']), 'materials,', len(rig['camera_ids']), 'cameras.', flush=True)
    return result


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


def _connected_attributes(tree):
    """Attribute nodes with an unmuted structural route to an active output."""
    reached, names = set(), set()
    def visit(n):
        ptr = n.as_pointer()
        if ptr in reached or n.mute:
            return
        reached.add(ptr)
        if n.type == 'ATTRIBUTE' and n.attribute_name:
            names.add(n.attribute_name)
        if n.type == 'GROUP' and n.node_tree:
            roots(n.node_tree)
        for s in n.inputs:
            for l in s.links:
                if not l.is_muted:
                    visit(l.from_node)
    def roots(t):
        for n in t.nodes:
            if n.type in ('OUTPUT_MATERIAL','GROUP_OUTPUT') and getattr(n,'is_active_output',True):
                visit(n)
    if tree is not None:
        roots(tree)
    return sorted(names)


def snapshot(scene, path, objects=None):
    """Audit a fully loaded scene without modifying its meshes, materials, frames or paths."""
    import bpy
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    original = _reference()['meshes']
    added = {}
    objects = [o for o in (scene.objects if objects is None else objects) if o.type == 'MESH']
    meshes, entries, materials, images = {}, {}, {}, {}
    for name in sorted({ob.data.name for ob in objects}):
        group = [ob for ob in objects if ob.data.name == name]
        me = group[0].data
        meshes[name], v, f = _mesh(me)
        for attr in sorted(set(meshes[name]['attributes']) - set(original.get(name,{}).get('attributes',{}))):
            added.setdefault(name,{})[attr] = _measure_attribute(me,me.attributes[attr],v,f)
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
    result['rig'] = _rig(scene)
    result['connected_attributes'] = {k:_connected_attributes(m.node_tree)
                                      for k,m in _materials(scene).items()}
    result['new_attributes'] = added
    result['sha256'] = _digest(bpy.data.filepath)
    _write(path,result)
    print('QA snapshot',path.name,summary,flush=True)
    return result


def _measure_attribute(me, attr, vertices, faces):
    """Measure stored weights and their support, including any mixed-material boundaries."""
    info = dict(domain=attr.domain, type=attr.data_type, n=len(attr.data))
    if attr.data_type!='FLOAT' or attr.domain not in ('POINT','CORNER','FACE'):
        return info
    values = _get(attr.data,'value')
    info.update(finite=bool(np.isfinite(values).all()),sha256=_hash(values))
    if not info['finite'] or not len(values):
        return info
    active = values != 0
    info.update(nonzero=int(active.sum()), minimum=float(values.min()), maximum=float(values.max()))
    if attr.domain=='POINT' and active.any():
        pts = vertices[active]
        info['point_local_bounds'] = [pts.min(0).tolist(),pts.max(0).tolist()]
    mats = _get(me.polygons, 'material_index', dtype=np.int32)
    affected = np.zeros(len(me.materials),np.int64)
    used = np.zeros(len(vertices),bool)
    for start in range(0,len(faces),BATCH):
        tri = faces[start:start+BATCH]
        if attr.domain=='POINT':
            mask = active[tri].any(1)
        elif attr.domain=='CORNER':
            mask = active.reshape(-1,3)[start:start+BATCH].any(1)
        else:
            mask = active[start:start+BATCH]
        if mask.any():
            used[tri[mask]] = True
            affected += np.bincount(mats[start:start+BATCH][mask],minlength=len(affected))
    info.update(incident_triangles=int(affected.sum()),
                incident_slots={str(i):int(n) for i,n in enumerate(affected) if n})
    if used.any():
        bounds = vertices[used]
        info['triangle_local_bounds'] = [bounds.min(0).tolist(),bounds.max(0).tolist()]
    return info
