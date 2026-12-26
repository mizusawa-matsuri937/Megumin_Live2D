"""R2 static mesh audit, called from E02-F01 with python3 -B.

--body is reserved to the integrator after Blender has exited.
--local, --selftest never load a whole-character mesh.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import time

import numpy as np
import surface

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
R2 = HERE.parents[1]
R1 = R2.parent
TOOLS = R1 / 'team' / '09-geometry'
sys.path.insert(0, str(TOOLS))
import inspect_mesh as qa
import diagonals
import nail_audit
import reopen_checks
import selftest

# Keep the actual R1 shared.cpp in place. It includes the E02 source by relative path.
qa.OUT = qa.audit.QA = HERE
INDEX = ('ids', 'q', 'f', 'parent', 'faces')
POSE = ('Basis', 'half', 'rod')
CHANNELS = ('v', 'nail', 'uvw')
SOURCES = ([Path(__file__), Path(qa.audit.__file__), qa.audit.SOURCE,
            qa.LEGACY/'surface.cpp', qa.LEGACY/'predicates.hpp'] +
           [Path(m.__file__) for m in (qa, diagonals, nail_audit, reopen_checks, selftest, surface)])


def read(p):
    return json.loads(p.read_text())


def write(name, data):
    with tempfile.NamedTemporaryFile('w', encoding='utf-8', dir=HERE, delete=False) as out:
        json.dump(data, out, ensure_ascii=False, indent=2, allow_nan=False)
        out.write('\n')
    Path(out.name).replace(HERE / name)
    (HERE / name).chmod(0o644)


def sig(a):
    return qa.digest(np.ascontiguousarray(a))


def same(a, b):
    return a.dtype == b.dtype and a.shape == b.shape and sig(a) == sig(b)


def prefix(label):
    if label == 'r1':
        return R1/'work'/'reopen'
    if not re.fullmatch('[A-Za-z0-9_-]+', label):
        raise ValueError('Expected a filename prefix in continuation/work')
    return R2/'work'/label


def local_file(label, side):
    p = prefix(label)
    return p.with_name(p.name + side + '.npz')


def load(p):
    with np.load(p, allow_pickle=False) as z:
        return {k: z[k] for k in z.files if k in INDEX + POSE + CHANNELS + ('vn',)}


def body(lib):
    source = R2/'work'/'reopen.npz'
    for s in 'LR':
        if not local_file('reopen', s).is_file():
            raise FileNotFoundError(local_file('reopen', s))
    old = read(TOOLS / 'reopen-body.json')
    r = qa.body(lib, source)
    r['input_file'] = str(source.relative_to(R2))
    r['scope'] = '主控独立运行。重开后的静态连续身体，排除头部、衣物及形态变形。'
    r['r1_comparison'] = {
        'original_point_and_face_counts': (r['vertices'],r['faces']) == (old['vertices'],old['faces']),
        'same_triangle_order': r['face_sha256'] == old['face_sha256'],
        'no_new_sharp_folds': r['baseline']['folds_over_150_identical'],
        'same_count_opposing_vertex_averages': all(r[k] == old[k] for k in
            ('faces_opposing_one_or_more_vertex_averages','faces_opposing_all_vertex_averages')),
        'both_patches_match_body': r.get('patch_embedding',{}).get('ok',False),
        'outward_single_shell': r['orientation']=='outward' and r['euler']==2 and
                                r['face_components']==r['vertex_components']==1,
    }
    for k, ok in r['r1_comparison'].items():
        if not ok:
            r['issues'].append('r1_comparison/' + k)
    r['ok'] = not r['issues']
    return r


def test(lib):
    cases = selftest.regression(lib)
    pairs = selftest.trial(lib)
    diagonals.test(lib)
    same_edge = np.array([[[0,0],[1,0],[0,1]], [[0,1],[1,0],[1,1]]],float)
    assert nail_audit.overlaps(same_edge)[1] == 0
    assert nail_audit.overlaps(same_edge[[0,0]])[1] == 1
    assert nail_audit.overlaps(np.array([same_edge[0], same_edge[1]-.25]))[1] == 1
    return dict(ok=True,shared=pairs,cases=cases,diagonal_cases=4,nail_cases=3,surface=surface.test())


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument('--body', action='store_true', help='integrator only, R2 work/reopen.npz')
    mode.add_argument('--local', metavar='PREFIX', help='r1 / mix / reopen, or a local candidate prefix')
    mode.add_argument('--selftest', action='store_true')
    ap.add_argument('--candidate', default='mix', help='coordinate and material input to compare to --local reopen')
    args = ap.parse_args()
    if not __debug__:
        ap.error('do not disable assertions')
    if args.local=='reopen' and args.candidate=='reopen':
        ap.error('readback source cannot be the readback itself')
    start = time.monotonic()
    # Control compiler scratch, compiler module cache, E02 build and test staging.
    with tempfile.TemporaryDirectory(dir=HERE, prefix='scratch-') as work:
        os.environ.update(TMPDIR=work, TMP=work, TEMP=work, CLANG_MODULE_CACHE_PATH=work+'/modules')
        with qa.audit.kernel() as lib:
            if args.body:
                report, name = body(lib), 'reopen-body.json'
            elif args.selftest:
                report, name = test(lib), 'selftest.json'
            else:
                prefix(args.local)
                prefix(args.candidate)
                report = local(lib, args.local, args.candidate)
                name = args.local+'-feet.json'
    # Use relative paths since the two audit.py sources have distinct roles.
    report.update(source_sha256={str(p.resolve().relative_to(R1.parent)):hashlib.sha256(p.read_bytes()).hexdigest()
                                 for p in SOURCES}, peak_rss_MiB=qa.audit.peak_mib(),
                  total_seconds=round(time.monotonic()-start,3))
    write(name, report)
    print(name, {k:report[k] for k in ('ok','issues','warnings','all_intersections',
          'max_dihedral_deg','peak_rss_MiB','total_seconds') if k in report})
    return 0 if report['ok'] else 1


def angle(a,b):
    """Stable angle in degrees including zero at equal triangles."""
    return np.degrees(np.arctan2(np.linalg.norm(np.cross(a,b), axis=-1), (a*b).sum(axis=-1)))


def stats(x):
    return dict(zip(('min','median','p95','p99','max'),np.percentile(x,[0,50,95,99,100]).tolist()))


def offsets(x, target, ids):
    """At equal triangle indices all barycentric displacements are convex combinations."""
    delta = x.astype('d') - target
    d = np.linalg.norm(delta,axis=1)
    index = int(np.argmax(d))
    return dict(vertex_distance_BU=stats(d), changed_vertices=int((d>0).sum()),
                rms_BU=float(np.sqrt(np.mean(d*d))), max_at_point_id=int(ids[index]) if d[index] else None,
                xyz_delta_at_max_BU=delta[index].tolist(), byte_identical=same(x,target))


def distortion(v,r1):
    f,q,ids = r1['f'],r1['q'],r1['ids']
    pts,base = v.astype('d'),r1['v'].astype('d')
    normal = qa.normals(pts,f)
    rotation = angle(normal, qa.normals(base,f))
    p = pts[q]
    edge = np.roll(p,-1,axis=1)-p
    corner_normals = qa.unit(np.cross(edge,np.roll(edge,-1,axis=1)))
    warp = angle(corner_normals[:,:2],corner_normals[:,2:])
    angles = angle(edge,-np.roll(edge,1,axis=1))
    n0 = qa.unit(r1['vn'].astype('d'))
    signed = ((pts-base)*n0).sum(1)
    unchanged = base[:,2] >= .2715
    changed = (pts!=base).any(axis=1)
    high = base[:,2]>=.06
    support = base[:,2]<.01801
    def triangle_area(vertices):
        a,b,c = vertices[f].transpose(1,0,2)
        return .5*np.linalg.norm(np.cross(b-a,c-a),axis=1)
    areas = triangle_area(pts)
    ratios = areas/triangle_area(base)
    worst = int(rotation.argmax())
    quad,diag = np.unravel_index(np.argmax(warp),warp.shape)
    return dict(vs_r1=offsets(v,r1['v'],ids),projected_along_r1_point_normals_BU=stats(signed),
                high_point_count=int(high.sum()), high_points_identical=same(v[high],r1['v'][high]),
                changed_z_ge_006=int((changed&high).sum()),
                highest_changed_r1_z_BU=float(base[changed,2].max()) if changed.any() else None,
                support_count=int(support.sum()), supports_identical=same(v[support],r1['v'][support]),
                min_z_BU=float(pts[:,2].min()),
                unchanged_upper_points=int(unchanged.sum()),
                upper_points_identical=same(v[unchanged],r1['v'][unchanged]),
                normal_rotation_deg=stats(rotation),reversed_or_perpendicular=int((rotation>=90).sum()),
                worst_rotation_triangle=int(r1['faces'][worst]), area_ratio_to_r1=stats(ratios),
                quad_corner_angle_deg=stats(angles), quad_warp_both_splits_deg=stats(warp),
                worst_warp_quad_local=int(quad), worst_warp_global_point_ids=ids[q[quad]].tolist(),
                worst_warp_diagonal=('02','13')[diag], number_warp_ge_45=int((warp>=45).any(1).sum()))


def local(lib,label,candidate):
    feet,alt,nails,readback = {},{},{},{}
    readout = label in ('r1','reopen')
    for side in 'LR':
        path = local_file(label,side)
        r1 = load(local_file('r1',side))
        data = load(path)
        missing = [k for k in CHANNELS + (INDEX + POSE + ('vn',) if readout else ()) if k not in data]
        if missing:
            raise ValueError(f'Missing {side} channels: {missing}')
        if any(data[k].shape!=r1[k].shape or data[k].dtype!=r1[k].dtype or not np.isfinite(data[k]).all()
               for k in data):
            raise ValueError(f'{side} has incompatible or nonfinite channels')
        v = qa.audit.require(data['v'], np.float32)
        r = feet[side] = qa.foot(lib,path,side)
        r['input_file'] = str(path.relative_to(R1))
        r['input_sha256'] = qa.digest(path.read_bytes())
        r['index_provenance'] = '实测回读' if readout else '候选输入，未提供的索引沿用 E02'
        r['distortion'] = d = distortion(v,r1)
        if same(data.get('f',r1['f']),r1['f']) and not r['zero_area_faces']:
            r['distance_to_r1'] = surface.compare(r1['v'], v, r1['f'])
        alt[side] = diagonals.analyze(v,r1['q'],lib)
        # evaluate() takes an absolute string prefix joined with the side name.
        # Its relative fallback remains E02-F01/work/{L,R}.npz for parent labels.
        nails[side] = nail_audit.evaluate(str(prefix(label)), side)
        if not readout and 'f' in data:
            nails[side]['triangles'] = 'candidate input'
        checks = {
            'r1_index_channels': all(same(data[k],r1[k]) for k in INDEX if k in data),
            'no_reverse_vs_r1_or_e02': d['reversed_or_perpendicular']==r['normal_rotation']['over_90']==0,
            'no_nonconvex_quads': r['quads']['projected_nonconvex']==0,
            'no_opposed_area_averages': r['faces_opposing_one_or_more_vertex_averages']==0,
            'protected_upper_19_rings': d['upper_points_identical'] and d['unchanged_upper_points']==1824,
            'r2_edit_limits': d['high_points_identical'] and d['supports_identical'] and
                              d['min_z_BU']>=float(np.float32(.018)),
            'weight_bounds': (r['nail']['min']>=0 and r['nail']['max']<=1),
            'nail_supports': nails[side]['ok'],
            'both_splits': alt[side]['ok'],
            'consistent_geometry': alt[side]['mesh_sha256']==r['vertex_sha256']==nails[side]['mesh_sha256'],
            'consistent_parameters': nails[side]['uvw_sha256']==r['uvw']['sha256'],
        }
        if readout:
            src = R1/'work'/f'selected{side}.npz' if label=='r1' else local_file(candidate,side)
            proposal = load(src)
            proof = readback[side] = dict(input_file=str(src.relative_to(R1)),input_sha256=qa.digest(src.read_bytes()),
                              channels_byte_identical={k:same(data[k],proposal[k]) for k in CHANNELS},
                              actual_pose_coordinates={k:same(data[k],v) for k in POSE},
                              surface_offset=offsets(v,proposal['v'],r1['ids']))
            proof['readout_hashes'] = {k:sig(data[k]) for k in sorted(data)}
            checks.update(source_attributes=all(proof['channels_byte_identical'].values()),
                          local_pose_consistency=all(proof['actual_pose_coordinates'].values()),
                          actual_normals=r['vertex_normals']['opposed_corners']==0)
        r['r2_checks'] = checks
        r['issues'].extend(name for name,ok in checks.items() if not ok)
        r['ok'] = not r['issues']
        print(side, r['ok'], 'issues',r['issues'],'intersections',r.get('all_intersections'),
              'fold_deg',round(r['max_dihedral_deg'],3),'warp_deg',round(d['quad_warp_both_splits_deg']['max'],3),
              'nail_supports',nails[side]['separate_supports'],'delta_max_BU',d['vs_r1']['vertex_distance_BU']['max'])
    for table in (alt,nails,feet):
        table['ok'] = all(table[s]['ok'] for s in 'LR')
    nails.update(exponent=nail_audit.EXPONENT,outer_radius=nail_audit.HALO,area2_tolerance=1.e-14)
    write(label+'-diagonals.json',alt)
    write(label+'-nails.json',nails)
    if readout:
        body_count = read(TOOLS/'reopen-body.json')['vertices']
        patches = {s:load(local_file(label,s)) for s in 'LR'}
        readback['expected_channel_sha256'] = {name:reopen_checks.expected_channel_hash(patches,key,body_count)
                    for name,key in [('F01 Nail','nail'),('F01 parameter','uvw')]}
        readback['ok'] = feet['ok']
        write(label+'-proof.json',readback)
    feet.update(scope='世界 BU，每侧单独截取至小腿 96 边切口。changed_vertices 和 normal_rotation 对照 E02，distortion 对照 R1。',
                method='沿用 E02 精确方向判定和 R1 共边共点补查。两种对角线分别测法线夹角和额外交叠。')
    return feet


if __name__=='__main__':
    raise SystemExit(main())
