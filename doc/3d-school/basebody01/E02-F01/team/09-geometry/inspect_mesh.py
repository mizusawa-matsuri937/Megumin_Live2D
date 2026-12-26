"""E02-F01 geometry QA. Run with Python 3 + NumPy, no Blender process required."""
from __future__ import annotations

import argparse
import ctypes as C
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import sys
import time

import numpy as np

sys.dont_write_bytecode = True
OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[1]
E02 = ROOT.parent / 'E02'
LEGACY = E02 / 'qa' / 'surface'
spec = importlib.util.spec_from_file_location('e02_surface', E02 / 'src' / 'audit.py')
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)
# Legacy --output and build directories are hardcoded. No file in E02 is modified.
audit.QA = OUT
audit.SOURCE = OUT / 'shared.cpp'


def digest(data):
    return hashlib.sha256(data).hexdigest()


def adjacent(lib, v, f):
    v = audit.require(v, np.float32)
    f = audit.require(f, np.int32)
    fn = lib.audit_adjacent
    fn.argtypes = [C.c_void_p, C.c_void_p, C.c_uint32, C.c_uint32,
                   C.c_void_p, C.c_void_p, C.c_uint32]
    fn.restype = C.c_int
    results = np.zeros(6, 'uint64')
    samples = np.zeros((32, 3), 'uint32')
    code = fn(v.ctypes.data, f.ctypes.data, len(v), len(f),
              results.ctypes.data, samples.ctypes.data, len(samples))
    if code:
        raise RuntimeError(f'adjacent test failed, code {code}')
    return dict(zip(['vertex_only_pairs', 'edge_pairs', 'extra_vertex_contacts',
                     'extra_edge_overlaps', 'duplicates'], results[:5].tolist()),
                samples_f0_f1_shared_count=samples[:int(results[5])].tolist())


def scan(lib, v, f, full):
    result = audit.scan(v, f, lib, progress=full)
    raw_errors = result['issues']
    if not any(k in raw_errors for k in ('invalid_vertices', 'invalid_faces', 'zero_area_faces')):
        t0 = time.monotonic()
        extra = adjacent(lib, v, f)
        result['elapsed']['shared_s'] = round(time.monotonic()-t0, 6)
        result['shared_check'] = extra
        if (extra['vertex_only_pairs'] + extra['edge_pairs'] + extra['duplicates']
                != result['shared_vertex_pairs_skipped']):
            raw_errors.append('adjacent_pair_coverage')
        if extra['extra_vertex_contacts'] or extra['extra_edge_overlaps']:
            raw_errors.append('extra_adjacent_intersections')
        result['all_intersections'] = (result['self_intersections'] +
            extra['extra_vertex_contacts'] + extra['extra_edge_overlaps'] + extra['duplicates'])
    result['ok'] = not raw_errors
    return result


def load_npz(path):
    with np.load(path, allow_pickle=False) as z:
        return {k: z[k] for k in z.files if k in ('v','f','ids','q','vn','nail','uvw')}


def restored_digest(a, rows, source):
    """Stream the table with the approved patch rows restored in memory."""
    rows = np.concatenate(rows)
    source = np.concatenate(source)
    order = np.argsort(rows)
    rows, source = rows[order], source[order]
    if (rows[0]<0 or rows[-1]>=len(a) or (np.diff(rows)<=0).any() or
            a.dtype!=source.dtype or a.shape[1:]!=source.shape[1:]):
        raise ValueError('incompatible E02 restoration rows')
    h = hashlib.sha256()
    for start in range(0,len(a),131072):
        block = a[start:start+131072]
        lo,hi = np.searchsorted(rows,[start,start+len(block)])
        if hi>lo:
            block = block.copy()
            block[rows[lo:hi]-start] = source[lo:hi]
        h.update(np.ascontiguousarray(block))
    return h.hexdigest()


def patch_embedding(source, v, f, ref):
    """Confirm that the reopened patches equal the real body at original indices."""
    out = {}
    base_points, base_triangles, point_rows, face_rows = [], [], [], []
    for side in 'LR':
        with np.load(ROOT/'work'/f'{side}.npz', allow_pickle=False) as base:
            ids = base['ids']
            faces = base['faces']
            point_rows.append(ids)
            face_rows.append(faces)
            base_points.append(base['v'])
            base_triangles.append(ids[base['f']])
            patch = load_npz(source.with_name(source.stem+side+'.npz'))
            out[side] = dict(
                original_ids=np.array_equal(ids,patch['ids']),
                original_quads=np.array_equal(base['q'],patch['q']),
                xyz_identical=np.array_equal(v[ids],patch['v']),
                triangles_identical=np.array_equal(f[faces],ids[patch['f']]),
                original_z_ge_030_unchanged=np.array_equal(
                    v[ids][base['v'][:,2]>=.300],base['v'][base['v'][:,2]>=.300]))
    out['restored_xyz_hash_identical'] = restored_digest(v,point_rows,base_points)==ref['vertex_sha256']
    out['restored_triangles_hash_identical'] = restored_digest(f,face_rows,base_triangles)==ref['face_sha256']
    out['ok'] = (all(all(out[k].values()) for k in 'LR') and out['restored_xyz_hash_identical']
                 and out['restored_triangles_hash_identical'])
    return out


def body(lib, source):
    """Launched only by the central integrator after the full .blend is closed."""
    with np.load(source, allow_pickle=False) as z:
        v = audit.require(z['V'], np.float32)
        f = audit.require(z['F'], np.int32)
    print(f'BODY {len(v):,} vertices, {len(f):,} triangles', flush=True)
    r = scan(lib, v, f, True)
    ref = json.loads((LEGACY/'report.json').read_text())
    if r['vertices'] != ref['vertices'] or r['faces'] != ref['faces']:
        r['issues'].append('changed_body_counts')
    elif all(source.with_name(source.stem+s+'.npz').is_file() for s in 'LR'):
        r['patch_embedding'] = patch_embedding(source,v,f,ref)
        if not r['patch_embedding']['ok']:
            r['issues'].append('reopened_body_patch_mismatch')
    else:
        r['warnings'].append('missing_local_patch_exports')
    r['baseline'] = {
        'source': 'E02/qa/surface/report.json',
        'triangles_identical': r['face_sha256'] == ref['face_sha256'],
        'folds_over_150_identical': (
            r.get('dihedral_over_150') == ref['dihedral_over_150'] and
            r['locations'].get('fold_over_150') == ref['locations']['fold_over_150']),
        'original_folds_over_150': ref['dihedral_over_150']
    }
    r['ok'] = not r['issues']
    return r


def unit(a):
    return a / np.maximum(np.linalg.norm(a, axis=-1, keepdims=True), 1e-30)


def normals(v, f):
    a,b,c = v.astype('d')[f].transpose(1,0,2)
    return unit(np.cross(b-a, c-a))


def rim_and_inner(f, vcount):
    """Sorted undirected edges, their incident face indices, and oriented rim."""
    e = np.stack([f.ravel(), np.roll(f,-1,1).ravel()], axis=1)
    lo,hi = np.sort(e, axis=1).T
    key = lo.astype('int64')*vcount + hi
    order = np.argsort(key)
    starts = np.r_[0, np.flatnonzero(np.diff(key[order]))+1, len(order)]
    singles = starts[:-1][np.diff(starts)==1]
    doubles = starts[:-1][np.diff(starts)==2]
    return (e[order[singles]], e[order[doubles]],
            order[doubles]//3, order[doubles+1]//3)


def is_cycle(edges):
    if not len(edges):
        return False
    links = {int(a):int(b) for a,b in edges}
    if len(links)!=len(edges) or set(links)!=set(links.values()):
        return False
    seen = set()
    i = start = int(edges[0,0])
    while i not in seen:
        seen.add(i)
        i = links[i]
    return i==start and len(seen)==len(links)


def quad_pair_test(q, f):
    """Both diagonals allowed, preserving each oriented quad's four edges."""
    split = f.reshape(-1,2,3)
    directed = np.stack((split, np.roll(split,-1,axis=2)),axis=-1).reshape(len(q),6,2)
    matched = np.zeros((len(q),6),dtype=bool)
    for i in range(4):
        edge = q[:,[i,(i+1)%4]]
        matched |= (directed==edge[:,None,:]).all(axis=-1)
    boundary_ok = ((~matched).sum(axis=1)==2)
    for i in range(4):
        edge = q[:,[i,(i+1)%4]]
        boundary_ok &= ((directed==edge[:,None,:]).all(axis=-1).sum(axis=1)==1)
    where = np.flatnonzero(boundary_ok)
    rest = directed[where][~matched[where]].reshape(-1,2,2)
    boundary_ok[where] &= (rest[:,0]==rest[:,1,::-1]).all(axis=1)
    return int((~boundary_ok).sum())


def foot(lib, path, side):
    base = load_npz(ROOT/'work'/f'{side}.npz')
    data = load_npz(path)
    v = audit.require(data['v'], np.float32)
    f = audit.require(data.get('f',base['f']), np.int32)
    q = data.get('q',base['q'])
    ids = data.get('ids',base['ids'])
    if v.shape!=base['v'].shape or f.shape!=base['f'].shape or q.shape!=base['q'].shape:
        raise ValueError('changes to original E02 local vertex or face counts')
    r = scan(lib,v,f,False)
    r.update(input_file=path.name,
             provided_channels=sorted(data.keys()),
             inherited_channels=[k for k in ('ids','f','q') if k not in data],
             triangle_indices_identical=np.array_equal(f, base['f']),
             quad_loops_identical=np.array_equal(q, base['q']),
             point_ids_identical=np.array_equal(ids, base['ids']))
    if not r['quad_loops_identical'] or not r['point_ids_identical']:
        r['issues'].append('quad_or_vertex_order_changed')
    if 'invalid_vertices' in r['issues'] or 'invalid_faces' in r['issues']:
        r['ok'] = False
        return r
    r['bad_quad_triangle_pairs'] = quad_pair_test(base['q'], f)
    if r['bad_quad_triangle_pairs']:
        r['issues'].append('quad_triangle_mismatch')
    rim,edges,a,b = rim_and_inner(f,len(v))
    rim0 = rim_and_inner(base['f'],len(v))[0]
    border_ids = np.unique(rim)
    cut = dict(
        expected_edges=len(rim0), actual_edges=len(rim),
        oriented_ring_identical=np.array_equal(rim, rim0),
        one_cycle=is_cycle(rim),
        vertices_unchanged=np.array_equal(v[border_ids], base['v'][border_ids]),
        z_min_BU=float(v[border_ids,2].min()) if len(border_ids) else None)
    r['calf_cut'] = cut
    # An isolated foot ends at a defined calf section. Validate this exact
    # disk instead of applying an artificial cap or reporting a closed body.
    if (r['euler']==1 and len(rim0)==len(rim)==96 and cut['one_cycle']
        and cut['oriented_ring_identical'] and cut['vertices_unchanged']):
        r['issues'] = [k for k in r['issues'] if k not in ('boundary_edges','expected_sphere_topology')]
        r['expected_local_topology'] = 'one open disk at the unchanged 96-edge calf cut'
    else:
        r['issues'].append('unexpected_calf_boundary')
    for k in ('signed_volume_BU3','uniform_volume_center_BU','orientation'):
        r.pop(k,None)
    r['locations'].pop('boundary',None)
    r['locations'].pop('uniform_centroid',None)
    v0 = base['v']
    touched = (v!=v0).any(axis=1)
    r['changed_vertices'] = int(touched.sum())
    r['highest_changed_baseline_z_BU'] = float(v0[touched,2].max()) if touched.any() else None
    norm = normals(v, f)
    theta = np.degrees(np.arccos(np.clip((norm*normals(v0, f)).sum(axis=1), -1,1)))
    r['normal_rotation'] = dict(
        reference='same triangle triplets at original E02 vertex positions',
        max_deg=float(theta.max()), p99_deg=float(np.percentile(theta,99)),
        over_90=int((theta>90).sum()))
    if r['normal_rotation']['over_90']:
        r['warnings'].append('large_displacement_from_initial_normal')
    p = v.astype('d')[base['q']]
    e = np.roll(p,-1,axis=1)-p
    corner = np.cross(e,np.roll(e,-1,axis=1))
    cos = np.einsum('ijk,ik->ij',unit(corner),unit(corner.mean(1)))
    r['quads'] = dict(total=len(q), projected_nonconvex=int((cos<=0).any(1).sum()),
        minimum_corner_normal_dot=float(cos.min()))
    if r['quads']['projected_nonconvex']:
        r['warnings'].append('nonconvex_quads')
    angles = np.degrees(np.arccos(np.clip((norm[a]*norm[b]).sum(1),-1,1)))
    worst = np.argsort(-angles)[:8]
    r['folds'] = dict(
        n_ge_30=int((angles>=30).sum()), n_ge_45=int((angles>=45).sum()),
        n_ge_60=int((angles>=60).sum()), n_ge_75=int((angles>=75).sum()),
        worst=[dict(deg=float(angles[i]),local_edge=edges[i].tolist(),
                    global_edge=ids[edges[i]].tolist(),xyz_BU=v[edges[i]].astype('d').mean(0).tolist())
               for i in worst])
    if 'vn' in data:
        vn = data['vn'].astype('d')
        if vn.shape!=v.shape or not np.isfinite(vn).all():
            r['issues'].append('invalid_vertex_normals')
        else:
            lengths = np.linalg.norm(vn,axis=1)
            dots = np.einsum('ij,ikj->ik',norm,unit(vn)[f])
            r['vertex_normals'] = dict(min_norm=float(lengths.min()), max_norm=float(lengths.max()),
                max_unit_error=float(np.abs(lengths-1).max()), min_facing_dot=float(dots.min()),
                opposed_corners=int((dots<0).sum()))
            if np.abs(lengths-1).max()>=1e-4 or (dots<0).any():
                r['issues'].append('invalid_vertex_normals')
    if 'nail' in data:
        nail = data['nail']
        if len(nail)!=len(v) or not np.isfinite(nail).all():
            r['issues'].append('invalid_nail_channel')
        else:
            r['nail'] = dict(channels=list(nail.shape), sha256=digest(np.ascontiguousarray(nail)),
                min=float(nail.min()), max=float(nail.max()),
                active_vertices=int((nail.reshape(len(v),-1)!=0).any(1).sum()))
    if 'uvw' in data:
        param = data['uvw']
        if param.shape!=v.shape or not np.isfinite(param).all():
            r['issues'].append('invalid_nail_parameter')
        else:
            r['uvw'] = dict(sha256=digest(np.ascontiguousarray(param)),
                range=[param.min(axis=0).tolist(),param.max(axis=0).tolist()])
    r['ok'] = not r['issues']
    return r


def main():
    ap = argparse.ArgumentParser(description='E02-F01 independent geometry checks')
    opts = ap.add_mutually_exclusive_group(required=True)
    opts.add_argument('--prefix', help='path before L.npz/R.npz, e.g. work/fit')
    opts.add_argument('--body', type=Path, help='reopened V,F NPZ, integrator only')
    ap.add_argument('--label', required=True)
    args = ap.parse_args()
    if not re.fullmatch(r'[A-Za-z0-9_-]+',args.label):
        ap.error('label must be a plain identifier')
    start = time.monotonic()
    with audit.kernel() as lib:
        if args.body:
            source = args.body.resolve()
            if ROOT not in source.parents:
                ap.error('body source must be in E02-F01')
            r = body(lib, source)
            r['input_file'] = source.name
            r['scope'] = '重开后导出的完整静态母体 V/F。几何朝向及接触检查不包含独立头部、衣装和形态动画。'
            mode = 'body'
        else:
            paths = {s:Path(args.prefix+s+'.npz').resolve() for s in 'LR'}
            if any(ROOT not in p.parents for p in paths.values()):
                ap.error('local source must be in E02-F01')
            r = {s:foot(lib, p, s) for s,p in paths.items()}
            r['ok'] = all(r[s]['ok'] for s in 'LR')
            r['scope'] = '双侧各自截取足踝和小腿，切口须为 E02 原 96 边有向单环且位置不变。所有坐标为世界 BU。'
            mode = 'feet'
    files = [Path(__file__),OUT/'shared.cpp',Path(audit.__file__),LEGACY/'surface.cpp',LEGACY/'predicates.hpp']
    r.update(method='非共点用 E02 精确方向判定和包围盒树。共点、共边另行遍历，检查超出公共单形的重叠。零面积另计错。',
             source_sha256={p.name:digest(p.read_bytes()) for p in files},
             peak_rss_MiB=audit.peak_mib(), total_seconds=round(time.monotonic()-start,3))
    filename = OUT/(args.label+'-'+mode+'.json')
    filename.write_text(json.dumps(r,ensure_ascii=False,allow_nan=False,indent=2)+'\n')
    for it in ([r] if mode=='body' else [r['L'],r['R']]):
        print(json.dumps({k:it.get(k) for k in ('input_file','ok','issues','warnings',
            'vertices','faces','self_intersections','all_intersections','max_dihedral_deg','shared_check')},ensure_ascii=False)[:1150])
    print(filename.name, 'peak MiB',r['peak_rss_MiB'],'elapsed',r['total_seconds'])
    return 0 if r['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
