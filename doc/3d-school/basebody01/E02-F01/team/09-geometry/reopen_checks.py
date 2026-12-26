"""Tie the independent local metrics to the actual reopened patches and parent records.

Reads the compact NPZ exports and JSON manifests only. No Blender process, full
character file, full-size mesh dump, or external geometry package is required.
"""
import hashlib
import json
from pathlib import Path
import numpy as np

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]


def read(p):
    return json.loads(p.read_text())


def sig(a):
    return hashlib.sha256(np.ascontiguousarray(a)).hexdigest()


def expected_channel_hash(data,key,count):
    """Hash the expected field with zero rows outside the local patches."""
    rows=np.concatenate([data[s]['ids'] for s in 'LR'])
    if len(rows)!=len(np.unique(rows)) or rows.min()<0 or rows.max()>=count:
        raise ValueError('Invalid/disjoint point-id test failed')
    values=np.concatenate([data[s][key] for s in 'LR'])
    h=hashlib.sha256()
    for start in range(0,count,32768):
        block=np.zeros((min(count-start,32768),3),dtype='f')
        local=(rows>=start)&(rows<start+len(block))
        block[rows[local]-start]=values[local]
        h.update(block)
    return h.hexdigest()


def load(prefix,s):
    with np.load(ROOT/'work'/f'{prefix}{s}.npz',allow_pickle=False) as z:
        return {k:z[k] for k in z.files}


def results():
    model=read(ROOT/'records/model.json')
    built=read(ROOT/'records/build.json')
    picked=read(ROOT/'records/selection.json')
    report=read(ROOT/'qa/reopened.json')
    ref=read(ROOT.parent/'E02/qa/reopened.json')
    initial=read(ROOT/'qa/poses_before.json')
    current=read(ROOT/'qa/poses_final.json')
    whole=read(HERE/'reopen-body.json')
    mesh=read(HERE/'reopen-feet.json')
    nail=read(HERE/'reopen-nails.json')
    alt=read(HERE/'reopen-diagonals.json')
    data={s:load('reopen',s) for s in 'LR'}
    out={'model_record':model,'scope':'双足局部 NPZ 数据独立核验。原 E02、整身 UV、姿态及字段摘要读取主流程 JSON，未加载任何完整模型或全身 NPZ。'}
    checks={}
    for s,z in data.items():
        old=load('',s)
        selected=load('selected',s)
        for k in ('v','vn','q','f','faces','parent','ids','Basis','half','rod','uvw','nail'):
            if k not in z:
                raise ValueError(f'Missing reopened {s}/{k}')
        digest={k:sig(t) for k,t in sorted(z.items())}
        side={
            'all_finite':all(np.isfinite(t).all() for t in z.values()),
            'triangles_as_exported':mesh[s]['inherited_channels']==[] and nail[s]['triangles']=='reopened',
            'triangles_hash':digest['f']==mesh[s]['face_sha256'],
            'selected_xyz':digest['v']==picked[s]['xyz']==sig(selected['v'])==built['local'][s]['points'],
            'selected_nail':digest['nail']==picked[s]['nail']==sig(selected['nail'])==mesh[s]['nail']['sha256'],
            'selected_uvw':digest['uvw']==picked[s]['uvw']==sig(selected['uvw'])==nail[s]['uvw_sha256']==mesh[s]['uvw']['sha256'],
            'same_geometry_across_three_tests':digest['v']==mesh[s]['vertex_sha256']==nail[s]['mesh_sha256']==alt[s]['mesh_sha256'],
            'selected_file_match':hashlib.sha256((ROOT/'work'/f'selected{s}.npz').read_bytes()).hexdigest()==built['local'][s]['geometry_file'],
            'shape_keys_byte_identical':all(digest[k]==digest['v'] for k in ('Basis','half','rod')),
            'all_index_channels_as_E02':all(digest[k]==sig(old[k]) for k in ('q','f','faces','parent','ids')),
            'actual_normals':mesh[s]['vertex_normals']['opposed_corners']==0 and mesh[s]['vertex_normals']['max_unit_error']<1.e-4,
            'all_suites_passed':mesh[s]['ok'] and nail[s]['ok'] and alt[s]['ok'],
            'no_reversed_nonconvex_or_duplicated_geometry':(
                mesh[s]['quads']['projected_nonconvex']==0 and
                mesh[s]['normal_rotation']['over_90']==0 and
                mesh[s]['all_intersections']==0 and
                mesh[s]['duplicate_faces']==0 and mesh[s]['duplicate_vertices']==0),
        }
        out[s]=dict(checks=side,sha256=digest)
        checks[s]=all(side.values())
    checks.update(
        reopened=report['pass_all'] and model['sha256']==report['sha256'] and built['base']==ref['sha256'],
        body_report_matches_reopen=(whole['ok'] and whole['patch_embedding']['ok'] and
            report['hashes']['xyz']==whole['vertex_sha256'] and report['hashes']['triangles']==whole['face_sha256']),
        inherited_sharp_edges=whole['baseline']['folds_over_150_identical'],
        original_uv_digests=report['uv']==ref['UV'],
        original_triangles_and_loops=(report['hashes']['triangles']==ref['hashes']['triangles'] and
             report['corner_indices']==ref['hashes']['corner_indices']),
        original_counts=report['counts']==ref['counts'],
        original_pose_settings=(set(initial)==set(current)==set(report['keys'])=={'Basis','half','rod'} and
             all(current[k]['relative']==initial[k]['relative'] and current[k]['value']==initial[k]['value']==report['keys'][k]['value']
                 for k in initial)),
        restored_pose_record=all(report['keys'][k]['restored_hash']==initial[k]['hash'] and
            current[k]['hash']==report['keys'][k]['full_hash'] and report['keys'][k]['all_other_points_equal_E02']
            for k in initial),
        original_nonmask_fields=(set(built['gear']['fields'])=={'E02 Cover','E02 Guard'} and
            report['fields']=={**ref['fields'],**built['gear']['fields']}))
    channels={name:expected_channel_hash(data,key,report['counts']['vertices'])
              for name,key in [('F01 Nail','nail'),('F01 parameter','uvw')]}
    checks['nail_fields_zero_elsewhere']=channels==report['nail_channels']==built['attrs']
    links=['inspect_mesh.py','shared.cpp','diagonals.py','nail_audit.py','selftest.py','reopen_checks.py']
    out.update(checks=checks,expected_channel_sha256=channels,ok=all(checks.values()),
               scripts_sha256={name:hashlib.sha256((HERE/name).read_bytes()).hexdigest() for name in links})
    return out


if __name__=='__main__':
    r=results()
    (HERE/'reopen-proof.json').write_text(json.dumps(r,indent=2,ensure_ascii=False)+'\n')
    print(r['checks'])
    raise SystemExit(0 if r['ok'] else 1)
