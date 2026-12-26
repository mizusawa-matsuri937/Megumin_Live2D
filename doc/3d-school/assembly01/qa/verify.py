"""Independent checks on the read-only Blender snapshots. Run python3 -B qa/verify.py."""
import hashlib
import json
from pathlib import Path

import numpy as np

Q = Path(__file__).resolve().parent
A = Q.parent
ROOT = A.parents[2]
HD = A.parent / 'stage1g/blender_d02'
BD = A.parent / 'body01/stageC2-6b'
SOURCE_HEAD = '04   D02   |   Editable head'
HOST = 'C25B  |  红魔校服与腿靴'
HEAD_TRIS, BODY_TRIS = 4823456, 20234342


def load(p):
    return json.loads(p.read_text())


def digest(path):
    with path.open('rb') as source:
        return hashlib.file_digest(source, 'sha256').hexdigest()


def originals():
    result = {}
    for line in (Q / 'source.sha256').read_text().splitlines():
        expected, name = line.split('  ', 1)
        p = ROOT / name
        if p.resolve() not in {
            (HD / 'model/Megumin_04_D02.blend').resolve(),
            (BD / 'model/Megumin_School_C26B.blend').resolve(),
            *((ROOT / 'Megumin_3D_Reference/00_live2d_originals' / n).resolve() for n in (
                'live2d_fullbody_front.png', 'live2d_halfbody_front.png',
                'live2d_face_hat_closeup.png', 'live2d_legs_boots_highres.png'))
        }:
            raise ValueError(name)
        h = digest(p)
        result[name] = dict(bytes=p.stat().st_size, sha256=h, unchanged=expected == h)
    return result


def getmesh(report, name):
    return report['meshes'][report['objects'][name]['mesh']]


def headname(report):
    matches = [name for name in report['objects'] if getmesh(report, name)['triangles'] == HEAD_TRIS]
    if len(matches) != 1:
        raise ValueError(f'Expected exactly one D02 with {HEAD_TRIS} triangles, found {matches}.')
    return matches[0]


def contact(report):
    return np.sum([obj['ground_triangles_right_left'] for obj in report['objects'].values()], axis=0).tolist()


def jaw_treatment(value):
    if isinstance(value, dict):
        if value.get('attribute') == 'A01 · Jaw continuity':
            return value
        value = value.values()
    elif not isinstance(value, (list,tuple)):
        return {}
    for item in value:
        found = jaw_treatment(item)
        if found:
            return found
    return {}


def inspect(h, b, a):
    flags, evidence = {}, {}
    def check(name, condition):
        flags[name] = bool(condition)
    dh = load(HD / 'records/check.json')
    db = load(BD / 'records/reopened.json')
    expected_textures = set(dh['texture_hashes']) | {row[2] for row in db['textures'].values()}
    source = originals()
    evidence['sources'] = source
    check('both_originals_and_four_Live2D_files_unchanged',
          len(source) == 6 and all(v['unchanged'] for v in source.values()))
    src_body = source['doc/3d-school/body01/stageC2-6b/model/Megumin_School_C26B.blend']
    src_head = source['doc/3d-school/stage1g/blender_d02/model/Megumin_04_D02.blend']
    check('C26B_matches_delivery_record', src_body['bytes'] == db['bytes'] == 515476607 and
          src_body['sha256'] == db['sha256'] == 'eb5636c5aafe60ce4e69184bd452377347d61a315da88178b9b0bda8f11e3243')
    check('D02_matches_original', src_head['bytes'] == 363840116 and
          src_head['sha256'] == '033e97962948264667fcb476c0c2f42f2b9d3dda43eada6c52d6d823c259d360')
    out = A / 'model/Megumin_School_A01.blend'
    evidence['model'] = dict(file=out.name, sha256=digest(out), bytes=out.stat().st_size)
    record = load(A/'records/reopened.json')
    check('reopened_from_A01', a['file'] == out.name and record['ok'] and
          record['sha256'] == evidence['model']['sha256'] and record['summary'] == a['summary'])
    config = load(A/'records/assembly.json')
    plan = load(A/'records/shots.json')
    inventory = a.get('scenes',{})
    check('both_scenes_reopened',len(inventory)==2 and set(config['scenes'])==set(inventory))
    if all(k in inventory for k in config['scenes']):
        color,clay = (inventory[k] for k in config['scenes'])
        check('both_scenes_same_meshes', all(x['meshes']==24 and x['same_mesh_objects'] for x in [color,clay]))
        check('override_material_only_on_clay',color['material_override'] is None and
              clay['material_override']==config['clay'])
        check('both_scenes_same_environment',all(color[k]==clay[k] for k in
              ('engine','world','lights','view','markers','camera_count')))
        check('marker_schedule',color['markers']=={str(s['frame']):s['camera'] for s in plan})
        check('both_scenes_camera_count',len(plan)==color['camera_count']==clay['camera_count'])
        evidence['scenes'] = {k:{a:b for a,b in v.items() if a!='markers'} for k,v in inventory.items()}
    check('correct_source_scenes', h['scene'] == 'D02   |   Chin transition' and
          b['scene'] == '01  全身 · Live2D 材质')
    check('source_head_geometry_count', h['summary']['triangles'] == dh['triangles'] == HEAD_TRIS and
          h['summary']['vertices'] == dh['vertices'] == 2477769)
    check('source_body_counts', all(b['summary'][k] == v for k, v in
          dict(triangles=BODY_TRIS, mesh_objects=23, unique_meshes=21, materials=63).items()))
    check('correct_A01_counts', all(a['summary'][k] == v for k, v in
          dict(triangles=HEAD_TRIS+BODY_TRIS, mesh_objects=24, unique_meshes=22).items()))
    check('no_linked_asset', all(not x['linked'] for k in ('objects', 'materials', 'images') for x in a[k].values()))
    check('all_referenced_images_packed', all(x['packed'] for x in a['images'].values()))
    check('images_4k', all(x['size'] == [4096, 4096] for x in a['images'].values()))
    check('eight_packed_texture_payloads', len(expected_textures) == 8 and
          set(x['sha256'] for x in a['images'].values()) == expected_textures)
    originals_by_digest = {x['sha256']: x['colorspace'] for report in (h, b)
                           for x in report['images'].values()}
    check('texture_colorspaces', all(originals_by_digest.get(x['sha256']) == x['colorspace']
                                     for x in a['images'].values()))
    check('all_meshes_visible', all(ob['visible_render'] for ob in a['objects'].values()))
    check('scene_is_Cycles_Standard', a['engine'] == 'CYCLES' and a['view'] == 'Standard')
    check('no_new_modifier_or_shape_key', all(not o['modifiers'] for o in a['objects'].values()) and
          all(not m['shape_keys'] for m in a['meshes'].values()))
    check('all_xyz_indices_uvs_finite', all(m['finite'] and not m['invalid_indices'] and
          not m['nonfinite_area'] and all(u['finite'] and u['count'] == m['loops'] for u in m['uv'].values())
          for m in a['meshes'].values()))
    check('all_assigned_materials_present', all(
        all(k < len(o['slots']) and o['slots'][k] in a['materials'] for k, num in
            enumerate(a['meshes'][o['mesh']]['material_histogram']) if num)
        for o in a['objects'].values()))
    h0, h1 = headname(h), headname(a)
    oh, nh = h['objects'][h0], a['objects'][h1]
    hm0, hm1 = getmesh(h,h0), getmesh(a,h1)
    check('D02_original_mesh_name', h0 == SOURCE_HEAD)
    check('D02_matches_check_json', hm0['xyz'] == dh['location_digest_D02'])
    check('D02_local_vertices', hm0['xyz'] == hm1['xyz'])
    check('D02_source_all_local_fields', hm0 == hm1)
    evidence['D02_changed_fields'] = sorted(k for k in hm0.keys() | hm1.keys() if hm0.get(k) != hm1.get(k))
    check('D02_local_indices_uvs_and_normals', all(hm0[k] == hm1[k] for k in
          ('triangle_indices','edge_vertices','loop_vertices','loop_starts','uv','corner_normals','vertex_normals')))
    check('D02_assigned_material', oh['slots'] == nh['slots'] and
          all(h['materials'][m] == a['materials'][m] for m in oh['slots']))
    delta = np.array(nh['matrix']) @ np.linalg.inv(np.array(oh['matrix']))
    s = np.linalg.svd(delta[:3,:3], compute_uv=False)
    det = float(np.linalg.det(delta[:3,:3]))
    check('D02_positive_uniform_scale_rotation_translation',
          det > 0 and np.ptp(s) <= 1e-6 * s.max() and
          np.allclose(delta[3], [0,0,0,1], rtol=0, atol=1e-7))
    evidence['D02_Delta'] = dict(matrix=delta.tolist(), singular_values=s.tolist(), determinant=det)
    intended = np.array(load(A/'records/transforms.json')['fit'])
    fit_error = float(np.abs(delta - intended).max())
    evidence['matrix_max_error'] = fit_error
    check('D02_match_collision_tested_transform', fit_error < 1.e-6)
    if 'proportions' in nh:
        p = dict(nh['proportions'])
        p['floor'] = min(o['bounds'][0][2] for o in a['objects'].values())
        p['height'] = p['crown'] - p['floor']
        p['heads_intrinsic'] = p['height'] / p['scaled_H']
        p['heads_projected'] = p['height'] / p['projection_H']
        evidence['D02_proportions'] = p
        check('D02_independent_jaw_to_crown', abs(p['source_H'] - .6077567637) < 1.e-6)
        check('D02_independent_height_consistency', abs(p['source_H'] * s[0]-p['scaled_H']) < 1.e-6)
    check('C26B_source_host_xyz', getmesh(b, HOST)['xyz'] == db['host_sole_xyz'])
    assembly = load(BD / 'records/assembly.json')
    check('C26B_source_custom_normals',
          getmesh(b, HOST)['attributes']['custom_normal']['sha256'] == assembly['body']['all_custom'])
    check('C26B_all_recorded_surface_layers', all(
          getmesh(a, HOST)['attributes'][label]['sha256'] == value for label, value in assembly['surface'].items()))
    check('C26B_original_object_set', set(b['objects']) == set(a['objects']) - {h1})
    changed = {}
    near = {}
    for obj, old in b['objects'].items():
        if obj not in a['objects']:
            changed[obj] = ['missing']
            continue
        new = a['objects'][obj]
        before, after = getmesh(b,obj), getmesh(a,obj)
        diff = sorted(key for key in before.keys() | after.keys() if before.get(key) != after.get(key))
        if diff:
            changed[obj] = diff
        if before['area_below_1e_14_nonzero'] != after['area_below_1e_14_nonzero']:
            near[obj] = [before['area_below_1e_14_nonzero'], after['area_below_1e_14_nonzero']]
        check(f'world / {obj}', old['matrix'] == new['matrix'])
        check(f'lower_z076 / {obj}', old['below_world_z_076'] == new['below_world_z_076'])
        check(f'slots / {obj}', old['slots'] == new['slots'])
        check(f'topology_uvs_slots / {obj}', all(before[k] == after[k] for k in
              ('vertices','edges','faces','loops','edge_vertices','loop_starts','loop_vertices',
               'triangle_indices','triangles','uv','material_indices','smooth')))
        check(f'zero_area_ids / {obj}', before['zero_area_ids'] == after['zero_area_ids'])
        check(f'normals / {obj}', all(after[k][q] <= before[k][q]
              for k in ('vertex_normals','corner_normals') for q in ('bad','zero','nonunit')))
        if any(token in obj for token in ('H02-S','G02','胸扣','扣背','垂带','圆扣','腰带','银扣')):
            check(f'unchanged_detail / {obj}', not diff)
    evidence['C26B_changed_mesh_fields'] = changed
    check('only_host_mesh_changes', set(changed) == {HOST})
    check('host_changes_limited_to_positions_normals_and_bounds', not set(changed.get(HOST,[])).difference(
          {'xyz', 'local_bounds', 'vertex_normals', 'corner_normals', 'attributes'}))
    attrs0, attrs1 = (getmesh(z,HOST)['attributes'] for z in (b,a))
    evidence['C26B_host_attribute_changes'] = sorted(
        k for k in attrs0.keys() | attrs1.keys() if attrs0.get(k) != attrs1.get(k))
    check('host_original_attributes', all(
          k == 'custom_normal' or attrs0[k] == attrs1.get(k) for k in attrs0))
    evidence['changed_nonzero_area_below_1e_14_local'] = near
    evidence['C26B_material_changes'] = sorted(k for k in b['materials'] if b['materials'][k] != a['materials'].get(k))
    # Both the pure neck and its 2019 collar-transition faces refer to the same
    # source group. The source assignment, not a substring match, sets the scope.
    assignments = load(A/'records/body_groups.json')['materials']
    allowed = {k for k,v in assignments.items() if 'C26B · neck' in v.values()}
    check('body_non_neck_materials_retained', set(evidence['C26B_material_changes']).issubset(allowed))
    evidence['zero_area'] = {name: report['summary']['zero_area'] for name,report in [('D02',h),('C26B',b),('A01',a)]}
    check('same_zero_area_count', h['summary']['zero_area'] + b['summary']['zero_area'] == a['summary']['zero_area'])
    evidence['feet_right_left'] = contact(a)
    if 'z0_exact_triangles_right_left' in a['objects'][HOST]:
        evidence['feet_right_left_exact_z0'] = a['objects'][HOST]['z0_exact_triangles_right_left']
    check('ground_contact_count_by_side', contact(b) == contact(a) and min(contact(a)) > 0 and
          sum(evidence.get('feet_right_left_exact_z0',[])) == 4017)
    check('ground_plane_z0', abs(min(o['bounds'][0][2] for o in a['objects'].values())) < 1.e-7)
    sides = a['objects'][HOST]['leg_material_min_mean_max_y']
    evidence['leg_materials_y'] = sides
    check('right_wrap_left_stocking', sides.get('wrap',[0,0,1])[2] < 0 and sides.get('stocking',[-1])[0] > 0)
    evidence['summary'] = a['summary']
    neck = a.get('neck', {})
    evidence['neck'] = neck
    check('neck_patch_verified_on_reopen', bool(neck))
    if neck:
        check('neck / added_attributes', set(attrs1).difference(attrs0) == set(neck['added']))
        jaw = jaw_treatment(config)
        check('neck / no_undeclared_attributes',
              set(neck['added']) == ({'A01 · Jaw continuity'} if jaw else set()))
        for k,info in neck['added'].items():
            check(f'neck / added_point_mask / {k}', info['domain']=='POINT' and info.get('finite') and
                  info['outside_neck']==0 and info['used_vertices']>0 and
                  info['sha256']==attrs1[k]['sha256'] and
                  0 <= info['value_range'][0] < info['value_range'][1] <= 1)
            if k == 'A01 · Jaw continuity':
                check('neck / jaw_mask_connected', neck.get('jaw_mask_connected'))
                check('neck / jaw_mask_reopened', info['type']=='FLOAT' and info.get('sha256')==jaw.get('sha256')
                      and info.get('used_vertices')==jaw.get('n_weighted') and
                      info['value_range'][1] <= jaw.get('strength',0)+1.e-6)
                if info.get('bounds'):
                    lo, hi = info['bounds']
                    check('neck / jaw_mask_location', lo[0]>.045 and hi[0]<.101 and lo[1]>-.024 and
                          hi[1]<.024 and lo[2]>.946)
        check('neck / match_collision_tested_patch', neck['patch_max_local_error'] == 0 and
              neck['patch_max_world_error'] < 1.e-6)
        domain = load(A/'research/neck/check.json')
        collision = load(A/'research/collision/final.json')
        check('neck / tested_patch_payload', digest(A/'research/neck/patch.npz') ==
              collision['sha256_patch'] == domain['patch_sha256'])
        check('collision / matrix_record', digest(A/'records/transforms.json') == collision['sha256_transforms']
              and np.array_equal(intended,collision['matrix'])
              and np.array_equal(intended,domain['matrix_D02_world_to_body']))
        check('neck / same_triangles_in_both_local_audits',
              neck['vertices_changed'] == domain['moved_vertices'] == collision['neck']['moved_vertices'] and
              neck['faces_touched'] == domain['affected_triangles'] == collision['neck']['affected_triangles'] and
              neck['material_slots'] == domain['material_ids'] == collision['neck']['affected_materials'])
        all_pairs = [(f'{part} / {body}',rec) for part, items in collision['static'].items()
                     for body, rec in items.items() if (part,body)!=('face','neck')]
        check('collision / no_unwanted_head_contacts', all(rec['contacts']==0 for label, rec in all_pairs))
        root = collision['neck']['after']
        check('collision / neck_clear_of_clothes', all(not root[k]['contacts'] for k in
              ('self_nonadjacent','host_nonadjacent','collar')) and not any(root['other_components'].values()))
        seam = domain['skin_contact']
        check('collision / skin_single_closed_intersection', seam['connected_components']==1 and
              seam['open_or_branched_nodes']==0 and seam['proper_triangle_pairs']==
              collision['static']['face']['neck']['contacts'])
        check('collision / upper_cap_contained', domain['upper_cap']['behind_skin_surface']==
              domain['upper_cap']['vertices']>0)
        # The local audit used float32 world samples. Bound displacement from
        # writing Blender transforms in float32 on the entire D02 source box.
        max_coord = np.max(np.abs(np.array(oh['bounds'])),axis=0)
        transform_bound = float(np.linalg.norm(np.abs(delta-intended)[:3] @ np.r_[max_coord,1.]))
        bound = transform_bound + np.sqrt(3)*(neck['patch_max_world_error']+2*np.finfo('f').eps)
        min_gap,label = min([(row['distance_BU'],name) for name,row in all_pairs] +
                            [(root['collar']['distance_BU'],'neck / collar')])
        evidence['clearance'] = dict(smallest_recorded_separation=float(min_gap),pair=label,
                                     upper_bound_roundoff_BU=float(bound),
                                     tested_pose_count=len(collision.get('rotations',[])))
        check('collision / gap_exceeds_roundoff', bound < min_gap)
        for key in ('outside_xyz_exact','outside_raw_normals_exact','outside_decoded_normals_exact'):
            check('neck / '+key, neck[key])
        for key in ('nonfinite_normals','zero_normals','nonunit_normals','reversed_or_collapsed','degenerate_after'):
            check('neck / '+key, neck[key] == 0)
        check('neck / changed', neck['vertices_changed'] > 0)
        check('neck / original_patch_area', neck['bounds_old'][0][2] > 0.90 and
              all(k.endswith('| neck') for k in neck['materials']))
    return dict(pass_all=all(flags.values()), passed=sum(flags.values()), count=len(flags),
                failed=[k for k, passed in flags.items() if not passed], evidence=evidence, checks=flags)


if __name__ == '__main__':
    report = inspect(*(load(Q / x) for x in ('source_head.json','source_body.json','reopened.json')))
    (Q / 'verification.json').write_text(json.dumps(report, indent=2, ensure_ascii=False)+'\n')
    print(report['passed'], '/', report['count'], 'failed:', report['failed'])
    print(json.dumps(report['evidence'], indent=2, ensure_ascii=False))
    raise SystemExit(0 if report['pass_all'] else 1)
