"""A02 independent local audit. Run after the parent has saved and reopened A02.
Requires A01 source fingerprints and the two retained sparse patches, not the
temporary local mesh exports or a second high-resolution Blender instance.
"""
import hashlib
import json
from pathlib import Path
from datetime import datetime

import numpy as np

Q = Path(__file__).resolve().parent
A = Q.parent
P = A.parent/'assembly01'
BASE_HASHES = {
    'model/Megumin_School_A01.blend':'366db7abdd9ee114ffa627db607d72b8b0867791e13277eb5e144d343cebbd16',
    'qa/source.sha256':'a0fc314eb5b24f50f39a1278dbb42d9e70434601e5b9999883d5239dc42fb40a',
    'qa/source_body.json':'b487173092a1ac201bb258f9cd10f45c5e1a3b002922da1701f9dd61822174f0',
    'qa/source_head.json':'5509ad51a275d656aa7d037dd4368760aace8499cc54d6be2160ec2cbb6dd979',
    'records/body_groups.json':'ef46eaf94f5a833fbef824bd4387a213b1b44dac9de976c1fd2aabe1c927d10b',
    'research/neck/patch.npz':'1b5d0dcc429724916eaef1c330790fa6b39e7ffe9dd5db7ac043c0ecef608cd8'
}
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
    for line in (P / 'qa/source.sha256').read_text().splitlines():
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


def body_status(current, baseline):
    archived='doc/3d-school/body01/stageC2-6b/model/Megumin_School_C26B.blend'
    source=BD/'model/Megumin_School_C26B.blend'
    observed=dict(line.split('  ',1)[::-1] for line in (A/'records/observed.sha256').read_text().splitlines())
    status=dict(path=archived, actual_bytes=current['bytes'], actual_sha256=current['sha256'],
                original_sha256='eb5636c5aafe60ce4e69184bd452377347d61a315da88178b9b0bda8f11e3243',
                original_path_matches_approved_hash=current['unchanged'],
                observed_sha256=observed.get(archived),
                same_as_after_drift=current['sha256']==observed.get(archived),
                mtime=datetime.fromtimestamp(source.stat().st_mtime).astimezone().isoformat(),
                used_as_A02_input=False)
    observed_snapshot=Q/'path_readonly.json'
    if observed_snapshot.exists():
        now=load(observed_snapshot)
        same={}
        for k in ('meshes','materials','images','summary','camera','scene','view','engine'):
            same[k] = baseline[k]==now[k]
        same['object_names'] = set(now['objects'])==set(baseline['objects'])
        same['source_object_fields'] = all(
              all(v==now['objects'].get(k,{}).get(field) for field,v in old.items())
              for k,old in baseline['objects'].items())
        status['readback_against_approved_C26B_snapshot']=same
    return status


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
    evidence['A01_baselines'] = {name:digest(P/name) for name in BASE_HASHES}
    for name, expected in BASE_HASHES.items():
        check('A01 unchanged / '+name,evidence['A01_baselines'][name]==expected)
    dh = load(HD / 'records/check.json')
    db = load(BD / 'records/reopened.json')
    expected_textures = set(dh['texture_hashes']) | {row[2] for row in db['textures'].values()}
    source = originals()
    evidence['sources'] = source
    # Do not conflate the live body path, whose bytes changed during this task,
    # with the exact byte-identical official file actually read for A02.
    body_path='doc/3d-school/body01/stageC2-6b/model/Megumin_School_C26B.blend'
    evidence['body_path_observation']=body_status(source[body_path],b)
    check('D02_and_four_Live2D_files_unchanged',len(source)==6 and
          all(v['unchanged'] for k,v in source.items() if k!=body_path))
    src_head = source['doc/3d-school/stage1g/blender_d02/model/Megumin_04_D02.blend']
    protected='recovery/Megumin_School_C26B.blend'
    retained=A/protected
    recorded=load(A/'records/assembly.json')['body_source']
    expected=next(x.split('  ',1)[0] for x in (A/'records/recovery.sha256').read_text().splitlines())
    evidence['body_input']=dict(path=protected,bytes=retained.stat().st_size,sha256=digest(retained))
    check('C26B_protected_source_is_independent_file',not retained.samefile(BD/'model/Megumin_School_C26B.blend'))
    check('C26B_input_path_recorded',recorded['path']==protected and
          recorded==load(A/'records/source_input.json'))
    check('C26B_input_matches_delivery_record', evidence['body_input']['bytes']==db['bytes']==515476607 and
          recorded['sha256']==expected==evidence['body_input']['sha256']==db['sha256']==
          'eb5636c5aafe60ce4e69184bd452377347d61a315da88178b9b0bda8f11e3243')
    check('D02_matches_original', src_head['bytes'] == 363840116 and
          src_head['sha256'] == '033e97962948264667fcb476c0c2f42f2b9d3dda43eada6c52d6d823c259d360')
    out = A / 'model/Megumin_School_A02.blend'
    evidence['model'] = dict(file=out.name, sha256=digest(out), bytes=out.stat().st_size)
    record = load(A/'records/reopened.json')
    check('reopened_from_A02', a['file'] == out.name and record['ok'] and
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
        check('both_scenes_A02', all('A02' in k for k in config['scenes']))
        check('all_cameras_orthographic',all(k['type']=='ORTHO' for k in a['cameras'].values()))
        check('all_cameras_recorded',set(a['cameras']) == {i['camera'] for i in plan})
        check('all_cameras_position_and_scale',all(
              np.allclose(a['cameras'][r['camera']]['m'],r['m'],atol=2.e-6,rtol=0)
              and abs(a['cameras'][r['camera']]['scale']-r['scale'])<1.e-6 for r in plan))
        check('front_and_requested_profile_views',{'front','jawL','jawR','half_l90','half_r90'}.issubset(
              {r['id'] for r in plan}))
        evidence['scenes'] = {k:{a:b for a,b in v.items() if a!='markers'} for k,v in inventory.items()}
    check('correct_source_scenes', h['scene'] == 'D02   |   Chin transition' and
          b['scene'] == '01  全身 · Live2D 材质')
    check('source_head_geometry_count', h['summary']['triangles'] == dh['triangles'] == HEAD_TRIS and
          h['summary']['vertices'] == dh['vertices'] == 2477769)
    check('source_body_counts', all(b['summary'][k] == v for k, v in
          dict(triangles=BODY_TRIS, mesh_objects=23, unique_meshes=21, materials=63).items()))
    check('correct_A02_counts', all(a['summary'][k] == v for k, v in
          dict(triangles=HEAD_TRIS+BODY_TRIS, mesh_objects=24, unique_meshes=22, materials=64, packed=8).items()))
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
    evidence['D02_changed_fields'] = sorted(k for k in hm0.keys() | hm1.keys() if hm0.get(k) != hm1.get(k))
    check('D02_changes_allow_coordinates_bounds_and_normals_only',
          set(evidence['D02_changed_fields']).issubset({'xyz','local_bounds','vertex_normals','corner_normals'}))
    check('D02_local_indices_and_uvs', all(hm0[k] == hm1[k] for k in
          ('triangle_indices','edge_vertices','loop_vertices','loop_starts','uv','material_indices','smooth')))
    check('D02_all_original_attributes', hm0['attributes']==hm1['attributes'])
    check('D02_degenerate_face_indices', hm0['zero_area_ids']==hm1['zero_area_ids'])
    check('D02_normals_valid',all(hm1[k][q] <= hm0[k][q] for k in
          ('vertex_normals','corner_normals') for q in ('bad','zero','nonunit')))
    locks=a.get('locks',{})
    check('D02_locks_patch_verified_on_reopen',bool(locks))
    evidence['locks']=locks
    if locks:
        for k in ('outside_xyz_exact','outside_raw_normals_exact','outside_decoded_normals_exact',
                  'outside_vertex_normals_exact'):
            check('locks / '+k,locks[k])
        for k in ('raw_normal_changed','nonfinite_normals','zero_normals','nonunit_normals',
                  'reversed_or_collapsed','degenerate_before','degenerate_after'):
            check('locks / '+k,locks[k]==0)
        reg=locks['domain']
        check('locks / each_tip_separate_component',reg['tip_components_separate'])
        check('locks / two_tip_components_only',reg['outside_lock_vertices']==0
              and sum(reg['changed_by_side_R_L'])==locks['vertices_changed']==locks['vertices_permitted']
              and min(reg['changed_by_side_R_L'])>0)
        check('locks / nonhair_face_count',reg['uv_non_hair_faces']==0 and reg['minimum_mask_red']>.5)
        check('locks / all_affected_faces_sampled',reg['uv_affected_faces']==locks['faces_touched'])
        check('locks / mask_image_matches_D02',reg['source_image'] in h['materials'][oh['slots'][0]]['images'])
        check('locks / tips_move_together',min(reg['moved_tip_displacement'])>0)
        check('locks / z_clipping_verified',locks['bounds_old'][1][2]<.4)
        check('locks / central_chin_outside_all_changes',reg['minimum_source_abs_y']>.05)
        check('locks / coordinates_exact_in_reopened_mesh',locks['patch_max_local_error']==0)
        check('locks / world_coordinate_roundoff',locks['patch_max_world_error']<1.e-7)
        with np.load(A/'research/locks/patch.npz') as lockfile:
            face_digest=hashlib.sha256(np.array(lockfile['fi'],dtype='<i4').tobytes()).hexdigest()
            check('locks / touched_face_indices_exact',face_digest==locks['touched_faces_sha256'])
            check('locks / strand_side_labels',reg['changed_by_side_R_L']==
                  [int((lockfile['labels']==k).sum()) for k in (-1,1)])
        evidence['head_locked_vertices']=hm1['vertices']-locks['vertices_changed']
        check('locks / no_new_material_or_attribute',locks['material_slots']==[0] and not locks['added'])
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
    check('D02_head_matrix_matches_assembly',np.allclose(np.array(nh['matrix']),
           np.array(config['head_local_to_world']),rtol=0,atol=1.e-6))
    check('D02_head_level',np.allclose(delta[:3,:3],np.eye(3)*s.mean(),atol=1.e-6,rtol=0))
    if 'proportions' in nh:
        p = dict(nh['proportions'])
        p['floor'] = min(o['bounds'][0][2] for o in a['objects'].values())
        p['height'] = p['crown'] - p['floor']
        p['heads_intrinsic'] = p['height'] / p['scaled_H']
        p['heads_projected'] = p['height'] / p['projection_H']
        evidence['D02_proportions'] = p
        check('D02_identity_measurements_on_reopen',abs(p['height']-config['geometry']['top'][2])<1.e-6
              and abs(p['scaled_H']-config['geometry']['H'])<1.e-6
              and abs(p['jaw_chin']-config['geometry']['chin'][2])<1.e-6
              and abs(p['heads_intrinsic']-config['geometry']['heads'])<1.e-5
              and abs(p['heads_projected']-p['heads_intrinsic'])<1.e-5)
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
    assignments = load(P/'records/body_groups.json')['materials']
    allowed = {k for k,v in assignments.items() if 'C26B · neck' in v.values()}
    check('body_non_neck_materials_retained', set(evidence['C26B_material_changes']).issubset(allowed))
    evidence['zero_area'] = {name: report['summary']['zero_area'] for name,report in [('D02',h),('C26B',b),('A02',a)]}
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
                    check('neck / jaw_mask_location',lo[0]>.014 and hi[0]<.085 and lo[1]>-.024
                          and hi[1]<.024 and lo[2]>.938 and info['outside_neck']==0)
        if 'ear' in config['treatment']:
            treatment_ear=config['treatment']['ear']
            upper=neck.get('upper',{})
            check('neck / ear_tint_reopened',upper.get('connected') and
                  upper['interpolation']=='SMOOTHERSTEP' and
                  np.allclose(upper['band'],treatment_ear['band'],atol=1e-7,rtol=0) and
                  np.allclose(upper['tint'],treatment_ear['upper_tint'],atol=1e-7,rtol=0) and
                  treatment_ear['mask']==jaw['attribute'])
        else:
            check('neck / no_unrecorded_ear_tint','upper' not in neck)
        check('neck / match_collision_tested_patch', neck['patch_max_local_error'] == 0 and
              neck['patch_max_world_error'] < 1.e-6)
        domain = load(A/'research/neck/check.json')
        collision = load(A/'research/collision/final.json')
        check('neck / tested_patch_payload', digest(A/'research/neck/patch.npz') ==
              collision['sha256_patch'] == domain['patch_sha256'])
        treatment=config['treatment']['patches']
        for kind in ('locks','neck'):
            patch=a[kind]
            check('collision / recorded_payload '+kind,
                  patch['patch_sha256']==treatment[kind]['sha256']==
                  collision['sha256_patch' if kind=='neck' else 'sha256_locks']==
                  digest(A/'research'/kind/'patch.npz'))
            check('collision / moved_vertices '+kind,
                  patch['vertices_changed']==patch['vertices_permitted']==treatment[kind]['vertices']==
                  collision[kind]['moved_vertices'])
            check('collision / affected_faces '+kind,
                  patch['faces_touched']==collision[kind]['affected_triangles'])
            check('collision / no_flips '+kind,collision[kind]['normals_rotated_90_or_more']==0 and
                  collision[kind]['zero_area_before_after']==[0,0])
        strands=collision['locks']
        check('collision / locks_same_reopened_domain',
              strands['moved_right_left']==locks['domain']['changed_by_side_R_L'] and
              strands['nonhair_triangles']==locks['domain']['uv_non_hair_faces']==0)
        check('collision / no_new_locks_self_intersections',not strands['new_nonadjacent_face_pairs'])
        check('collision / no_open_hair_seams',strands['split_seams']==0)
        check('collision / static_not_clipped', min(collision['clip_bound'].values())>0)
        check('collision / all_102_rigid_samples',len(collision['rotations'])==102)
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
        aperture=load(A/'research/collision/aperture.json')
        evidence['ear_window']=aperture
        check('collision / ear_window_same_patch',aperture['patch_sha256']==neck['patch_sha256'])
        check('collision / ear_window_coverage',aperture['n_slices']==2500 and
              aperture['gap_count']==0 and aperture['projected_uncovered_area_BU2']==0)
        ring=load(A/'research/collision/seam.json')
        check('collision / both_connectivity_checks_agree',
              ring['pairs']==ring['points']==seam['proper_triangle_pairs'] and len(ring['loops'])==1
              and ring['degree_histogram']=={'2':ring['points']}
              and abs(ring['loops'][0]['length_BU']-seam['length_BU'])<1.e-6)
        check('collision / upper_cap_contained', domain['upper_cap']['behind_skin_surface']==
              domain['upper_cap']['vertices']>0)
        # The local audit used float32 world samples. Bound displacement from
        # writing Blender transforms in float32 on the entire D02 source box.
        max_coord = np.max(np.abs(np.array(oh['bounds'])),axis=0)
        transform_bound = float(np.linalg.norm(np.abs(delta-intended)[:3] @ np.r_[max_coord,1.]))
        bound = transform_bound + np.sqrt(3)*(neck['patch_max_world_error']+
                  s[0]*locks['patch_max_world_error']+2*np.finfo('f').eps)
        min_gap,label = min([(row['distance_BU'],name) for name,row in all_pairs] +
                            [(root['collar']['distance_BU'],'neck / collar')])
        evidence['clearance'] = dict(smallest_recorded_separation=float(min_gap),pair=label,
                                     upper_bound_roundoff_BU=float(bound),
                                     tested_pose_count=len(collision.get('rotations',[])))
        check('collision / gap_exceeds_roundoff', bound < min_gap)
        for key in ('outside_xyz_exact','outside_raw_normals_exact','outside_decoded_normals_exact',
                    'outside_vertex_normals_exact'):
            check('neck / '+key, neck[key])
        for key in ('nonfinite_normals','zero_normals','nonunit_normals','reversed_or_collapsed',
                    'degenerate_before','degenerate_after','raw_normal_changed'):
            check('neck / '+key, neck[key] == 0)
        check('neck / changed', neck['vertices_changed'] > 0)
        check('neck / original_patch_area', neck['bounds_old'][0][2] > .938 and neck['material_slots']==[22] and
              all(k.endswith('| neck') for k in neck['materials']))
        region=neck['domain']
        check('profile / original_and_both_revisions',set(region)=={'C26B','A01','A02'} and
              all(len(d.get('samples',[]))==26 for d in region.values()))
        if all('samples' in d for d in region.values()):
            before,former,after=(region[k] for k in ('C26B','A01','A02'))
            angles={k:d['chord_deg_from_vertical'] for k,d in region.items()}
            check('profile / both_edges_and_axis_more_vertical',all(
                  abs(angles['A02'][k])<abs(angles['A01'][k]) for k in angles['A02']))
            check('profile / within_source_neck_slope_range',
                  max(abs(x) for x in angles['A02'].values()) <= max(abs(x) for x in angles['C26B'].values()))
            lo0,lo1,lo2=(d['depth_min_max'][0] for d in (before,former,after))
            evidence['profile'] = dict(chord_deg_from_vertical=angles, depth_restored_fraction=lo2/lo0,
                                       prior_depth_fraction=lo1/lo0,
                                       endpoint_z=[after['samples'][i][0] for i in (0,-1)])
            check('profile / throat_depth_restored',abs(lo2-lo0)<abs(lo1-lo0))
            samples=np.array(after['samples'])
            measured=[r for r in domain['transverse_sections'] if .94149<=r['z_BU']<=.95401]
            deviations=[max(abs(samples[np.argmin(abs(samples[:,0]-r['z_BU'])),k]-r[name])
                            for k,name in ((1,'posterior_X_BU'),(2,'anterior_X_BU'))) for r in measured]
            evidence['profile']['cross_check_max_delta_BU']=max(deviations)
            check('profile / independent_slice_matches',len(deviations)>=3 and max(deviations)<1.e-6)
    path_ok=evidence['body_path_observation']['original_path_matches_approved_hash']
    return dict(pass_all=all(flags.values()), passed=sum(flags.values()), count=len(flags),
                scope='A02 asset, exact construction inputs and QA baselines. Original live path tracked separately.',
                original_paths_unchanged=all(v['unchanged'] for v in source.values()),
                alerts=[] if path_ok else ['C26B main path SHA differs from the approved delivery. A02 uses the identical protected recovery file. See body_path_observation.'],
                failed=[k for k, passed in flags.items() if not passed], evidence=evidence, checks=flags)


if __name__ == '__main__':
    report = inspect(load(P/'qa/source_head.json'),load(P/'qa/source_body.json'),load(Q/'reopened.json'))
    (Q / 'verification.json').write_text(json.dumps(report, indent=2, ensure_ascii=False)+'\n')
    print(report['passed'], '/', report['count'], 'failed:', report['failed'])
    print(json.dumps({k:report['evidence'][k] for k in ('model','body_input','body_path_observation','summary','clearance','profile') if k in report['evidence']},indent=2,ensure_ascii=False))
    raise SystemExit(0 if report['pass_all'] else 1)
