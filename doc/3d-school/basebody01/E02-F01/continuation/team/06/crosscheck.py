"""Tie local exports to build and readback records. Never loads a whole mesh."""
import hashlib
from pathlib import Path

from audit import HERE, R2, R1, TOOLS, POSE, local_file, read, write


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def report():
    model = read(R2/'records/model.json')
    built = read(R2/'records/build.json')
    prev = read(R1/'qa/reopened.json')
    opened = read(R2/'qa/reopened.json')
    compare = read(R2/'qa/compare.json')
    poses = read(R2/'qa/poses_before.json')
    base = read(R1.parent/'E02/qa/reopened.json')
    whole = read(HERE/'reopen-body.json')
    local = read(HERE/'reopen-feet.json')
    proof = read(HERE/'reopen-proof.json')
    alt = read(HERE/'reopen-diagonals.json')
    nail = read(HERE/'reopen-nails.json')
    initial = read(TOOLS/'reopen-body.json')
    by_side = {}
    for s in 'LR':
        p = proof[s]
        f = local[s]
        digest = p['readout_hashes']
        by_side[s] = dict(
            all_local_suites_passed=f['ok'] and nail[s]['ok'] and alt[s]['ok'] and proof['ok'],
            readback_sha256=sha(local_file('reopen',s))==f['input_sha256'],
            selected_file=p['input_sha256']==sha(local_file('selected',s))==built['local'][s]['geometry_file'],
            selected_channels=all(p['channels_byte_identical'].values()),
            positions=digest['v']==built['local'][s]['points']==f['vertex_sha256']==alt[s]['mesh_sha256']==nail[s]['mesh_sha256'],
            triangles=digest['f']==f['face_sha256'] and f['inherited_channels']==[],
            nail_data=digest['nail']==f['nail']['sha256'] and digest['uvw']==nail[s]['uvw_sha256']==f['uvw']['sha256'],
            local_pose_data=all(digest[k]==digest['v'] for k in POSE),
            moved_vertices=f['distortion']['vs_r1']['changed_vertices']==compare['sides'][s]['moved'],
            highest_moved_below_006=compare['sides'][s]['zmax_old']<.06,
            support_preserved=f['distortion']['supports_identical'] and compare['sides'][s]['fixed_near_floor'],
            actual_vertex_normals=f['vertex_normals']['max_unit_error']<1.e-4 and f['vertex_normals']['opposed_corners']==0,
            zero_readback_error=p['surface_offset']['vertex_distance_BU']['max']==0,
        )
    tests = dict(
        both_sides=all(all(v.values()) for v in by_side.values()),
        verified_by_integrator=opened['pass_all'] and built['base']==base['sha256'] and
            model['sha256']==opened['sha256']==compare['R2'] and prev['sha256']==compare['R1'],
        whole_static_body=whole['ok'] and whole['patch_embedding']['ok'] and
            whole['vertex_sha256']==opened['hashes']['xyz']==built['pose_hashes']['surface'] and
            whole['face_sha256']==opened['hashes']['triangles']==initial['face_sha256'],
        inherited_folds=whole['baseline']['folds_over_150_identical'] and
            whole['locations']['fold_over_150']==initial['locations']['fold_over_150'],
        body_counts=opened['counts']==prev['counts']==base['counts'],
        corner_indices=opened['corner_indices']==prev['corner_indices']==base['hashes']['corner_indices'],
        original_uvs=opened['uv']==prev['uv']==base['UV'],
        unrelated_parts=built['unchanged_parts']==read(R1/'records/build.json')['unchanged_parts'],
        mask_fields_only=set(built['gear']['fields'])=={'E02 Cover','E02 Guard'} and
            opened['fields']=={**base['fields'],**built['gear']['fields']},
        no_nail_data_outside_patches=proof['expected_channel_sha256']==opened['nail_channels']==built['attrs'],
        original_pose_settings=set(poses)==set(opened['keys'])==set(POSE) and
            all(poses[k]['value']==opened['keys'][k]['value']==prev['keys'][k]['value'] for k in POSE),
        pose_coordinates=all(opened['keys'][k]['full_hash']==built['pose_hashes'][k] and
            opened['keys'][k]['restored_hash']==poses[k]['hash']==prev['keys'][k]['restored_hash'] and
            opened['keys'][k]['all_other_points_equal_E02'] for k in POSE),
    )
    return dict(ok=all(tests.values()),tests=tests,by_side=by_side,model_record=model,
                source_sha256=sha(Path(__file__)),
                scope='核对主控回读与全身审计 JSON、双足局部文件摘要及本组四份记录。未打开完整角色。')


if __name__ == '__main__':
    result = report()
    write('crosscheck.json',result)
    print(result['tests'])
    raise SystemExit(0 if result['ok'] else 1)
