"""Independent E02 single-surface QA. Run python3 -B src/audit.py from E02."""
from __future__ import annotations
import argparse
import contextlib
import ctypes as C
import hashlib
import json
from pathlib import Path
import resource
import shutil
import subprocess
import sys
import tempfile
import time

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
QA = ROOT/'qa'/'surface'
SOURCE = QA/'surface.cpp'
EMIT = C.CFUNCTYPE(None, C.c_char_p, C.c_double, C.c_int, C.c_int, C.c_double, C.c_double, C.c_double)
FLAGS = ['-std=c++17', '-O3', '-fno-fast-math', '-ffp-contract=off', '-Wall', '-Wextra']
FAULTS = ('invalid_vertices', 'invalid_faces', 'duplicate_vertices', 'duplicate_faces',
          'repeated_index_faces', 'zero_area_faces', 'zero_length_edges', 'loose_vertices',
          'boundary_edges', 'more_than_two_faces', 'inconsistent_winding_edges',
          'vertices_multiple_fans', 'self_intersections')
NOTES = ('tiny_positive_faces', 'thin_faces', 'vertices_valence_ge_12',
         'area_weighted_cancellation_vertices', 'faces_opposing_all_vertex_averages',
         'dihedral_over_150')
PAIR = {'cross','touch','coplanar_overlap','coplanar_touch','same_direction_faces',
        'fold_over_150','maximum_fold','duplicate_face'}
EDGE = {'duplicate_vertex','boundary','multi_face_edge','zero_edge'}
VERT = {'loose_vertex','one_ring_cancellation','disconnected_vertex_fan',
        'high_valence','invalid_vertex'}


@contextlib.contextmanager
def kernel():
    compiler = shutil.which('clang++') or shutil.which('g++')
    if not compiler:
        raise RuntimeError('C++17 compiler missing')
    with tempfile.TemporaryDirectory(dir=QA, prefix='build-') as tmp:
        target = Path(tmp)/'audit.so'
        shared = ['-dynamiclib'] if sys.platform=='darwin' else ['-shared','-fPIC']
        subprocess.run([compiler, *FLAGS, *shared, str(SOURCE), '-o', str(target)], check=True)
        lib = C.CDLL(str(target))
        lib.inspect_surface.argtypes = [C.c_void_p, C.c_void_p, C.c_uint32, C.c_uint32, EMIT]
        lib.inspect_surface.restype = C.c_int
        for name in ('probe_orient3', 'probe_orient2', 'probe_pair'):
            fn = getattr(lib, name)
            fn.argtypes = [C.c_void_p]
            fn.restype = C.c_int if name=='probe_pair' else C.c_double
        yield lib


def require(a, dtype):
    if not (a.dtype == dtype and a.ndim == 2 and a.shape[1] == 3 and 0<len(a)<=100_000_000):
        raise ValueError(f'expected nonempty {dtype} Nx3, got {a.shape} {a.dtype}')
    return np.require(a, requirements=['C', 'ALIGNED'])


def scan(v, f, lib, progress=False):
    v, f = require(v, np.float32), require(f, np.int32)
    values, samples, elapsed, callback_errors = {}, {}, {}, []

    @EMIT
    def event(label, val, a, b, x, y, z):
        try:
            key = label.decode('ascii')
            if a < 0:
                if key.endswith('_s'):
                    elapsed[key] = round(val, 6)
                    if progress:
                        print(key, elapsed[key], flush=True)
                else:
                    values[key] = val if '_BU' in key or key.endswith('_deg') else int(val)
                return
            if key in ('bounds', 'uniform_centroid'):
                samples.setdefault(key, []).append([x, y, z])
                return
            item = {'xyz_BU':[x,y,z] if key not in ('invalid_face','invalid_vertex') else None}
            if key in VERT:
                item['vertex'] = a
            elif key in EDGE:
                item['vertices'] = [a,b]
            elif key in PAIR:
                item.update(faces=[a,b], vertex_ids=[f[a].tolist(), f[b].tolist()])
            else:
                item.update(face=a, vertex_ids=f[a].tolist())
            if val or key in ('boundary', 'zero_area', 'smallest_area', 'one_ring_cancellation'):
                item['value'] = val
            samples.setdefault(key, []).append(item)
        except Exception as exc:
            callback_errors.append(repr(exc))

    code = lib.inspect_surface(v.ctypes.data, f.ctypes.data, len(v), len(f), event)
    if code or callback_errors:
        raise RuntimeError(f'Inspection failed, code {code}, errors {callback_errors[:2]}')
    faults = [key for key in FAULTS if values.get(key)]
    notes = [key for key in NOTES if values.get(key)]
    orientation = 'undetermined'
    if not values['invalid_vertices'] and not values['invalid_faces']:
        if values['vertex_components'] != 1 or values['face_components'] != 1:
            faults.append('multiple_components')
        if values['euler'] != 2:
            faults.append('expected_sphere_topology')
        if values['bvh_triangles']+values['zero_area_faces'] != len(f):
            faults.append('missing_triangles')
        if not faults:
            volume = values['signed_volume_BU3']
            orientation = 'outward' if volume>0 else 'inward' if volume<0 else 'indeterminate_zero_volume'
            if volume<=0:
                faults.append('nonpositive_volume')
    result = dict(ok=not faults, issues=faults, warnings=notes,
                  vertices=len(v), faces=len(f), **values,
                  bounds_BU=samples.pop('bounds', None), orientation=orientation,
                  vertex_sha256=hashlib.sha256(memoryview(v).cast('B')).hexdigest(),
                  face_sha256=hashlib.sha256(memoryview(f).cast('B')).hexdigest(),
                  locations=samples, elapsed=elapsed)
    centroid = samples.pop('uniform_centroid', None)
    if centroid and not faults:
        result['uniform_volume_center_BU'] = centroid[0]
    return result


def peak_mib():
    return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (2**20 if sys.platform=='darwin' else 1024), 2)


def run(source, out):
    t0 = time.monotonic()
    with kernel() as lib:
        with np.load(source, allow_pickle=False) as arrays:
            v = require(arrays['V'], np.float32)
            f = require(arrays['F'], np.int32)
        print(f'Surface V={len(v):,} F={len(f):,}', flush=True)
        result = scan(v, f, lib, progress=True)
    result.update(input_file=source.name, peak_rss_MiB=peak_mib(),
                  total_seconds=round(time.monotonic()-t0,3),
                  audit_source_sha256={p.name:hashlib.sha256(p.read_bytes()).hexdigest()
                                        for p in (Path(__file__),SOURCE,QA/'predicates.hpp')},
                  scope='世界 BU 坐标，单一静态三角网格。只核验几何绕序和曲面方向。未输入 Blender 着色法线。',
                  exclusions='自交对排除共享顶点编号，严格零面积面单独计错。不同编号即使坐标相同也要检查。',
                  testing='逐三角面包围盒和带精确回退的方向判定，接触总数含严格交叉、相切、共面重叠、共面贴边。')
    out.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2)+'\n'
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=out.parent, delete=False) as temp:
        temp.write(text)
    Path(temp.name).replace(out)
    print(json.dumps({k:result.get(k) for k in ('ok','issues','warnings','vertex_components',
                     'face_components','self_intersections','orientation','signed_volume_BU3',
                     'peak_rss_MiB','total_seconds')},ensure_ascii=False), flush=True)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='静态单壳独立审计')
    parser.add_argument('--input',type=Path,default=ROOT/'work'/'master.npz')
    parser.add_argument('--output',type=Path,default=QA/'report.json')
    args=parser.parse_args()
    if args.output.resolve().parent != QA or args.output.suffix != '.json':
        parser.error('output must be a JSON under E02/qa/surface')
    raise SystemExit(0 if run(args.input, args.output)['ok'] else 1)
