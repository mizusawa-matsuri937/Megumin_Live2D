"""E03 serial complete body inspection. Call in one process, with evaluated arrays.
with session() as scan:
    result = scan(V, F)  # World-space float32 Nx3 and actual int32 Mx3
No changes to input arrays or historical report directories.
"""
from __future__ import annotations
import contextlib, hashlib, importlib.util, json, os, sys, tempfile, time
from pathlib import Path
import numpy as np

HERE=Path(__file__).resolve().parent
B=HERE.parents[2]
BASE=json.loads((B/'E02-neck/qa/body.json').read_text())

def _module():
    spec=importlib.util.spec_from_file_location('e03_surface_audit',B/'E02-F01/team/09-geometry/inspect_mesh.py')
    mod=importlib.util.module_from_spec(spec)
    previous=sys.dont_write_bytecode
    try:
        sys.dont_write_bytecode=True
        spec.loader.exec_module(mod)
    finally:
        sys.dont_write_bytecode=previous
    return mod

def _fold_edges(data):
    out=set()
    for q in data.get('locations',{}).get('fold_over_150',[]):
        a,b=q['vertex_ids']
        out.add(tuple(sorted(set(a)&set(b))))
    return out

@contextlib.contextmanager
def session():
    """The compiler and its cache remain confined to a disposable directory."""
    mod=_module()
    sources=[Path(mod.__file__),mod.audit.SOURCE,Path(mod.audit.__file__),
             B/'E02/qa/surface/surface.cpp',B/'E02/qa/surface/predicates.hpp',Path(__file__)]
    provenance={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sources}
    with tempfile.TemporaryDirectory(dir=HERE,prefix='serial-') as temp:
        env=dict(TMPDIR=temp,TEMP=temp,TMP=temp,CLANG_MODULE_CACHE_PATH=temp+'/modules')
        previous={k:os.environ.get(k) for k in env}
        mod.audit.QA=Path(temp)
        with contextlib.ExitStack() as stack:
            try:
                os.environ.update(env)
                lib=stack.enter_context(mod.audit.kernel())
            finally:
                for k,v in previous.items():
                    if v is None: os.environ.pop(k,None)
                    else: os.environ[k]=v
            def scan(V,F,progress=False):
                t0=time.monotonic()
                q=mod.scan(lib,V,F,progress)
                current_edges=_fold_edges(q)
                baseline_edges=_fold_edges(BASE)
                same_counts=all(q[k]==BASE[k] for k in ('vertices','faces'))
                if not same_counts:
                    q['issues'].append('changed_body_counts')
                if q.get('all_intersections') is None:
                    q['issues'].append('incomplete_adjacent_scan')
                q['ok']=not q['issues']
                q['baseline']={
                    'source':'E02-neck/qa/body.json',
                    'counts_unchanged':same_counts,
                    'vertex_sha256_same':BASE['vertex_sha256']==q['vertex_sha256'],
                    'triangles_sha256_same':BASE['face_sha256']==q['face_sha256'],
                    'volume_signed_ratio':q['signed_volume_BU3']/BASE['signed_volume_BU3'] if 'signed_volume_BU3' in q else None,
                    'area_ratio':q['area_BU2']/BASE['area_BU2'] if 'area_BU2' in q else None,
                    'dihedral_over_150_original':BASE['dihedral_over_150'],
                    'new_fold_edges_in_samples':sorted(current_edges-baseline_edges),
                    'over_150_samples_complete':len(current_edges)==q.get('dihedral_over_150'),
                    'opposing_all_vertex_averages_original':BASE['faces_opposing_all_vertex_averages'],
                    'opposing_some_vertex_averages_original':BASE['faces_opposing_one_or_more_vertex_averages'],
                }
                q.update(source_sha256=provenance,scope='Body only. Actual triangle pairs, including excess contacts at shared vertices and edges. Signed volume unreliable for intersecting shells.',
                         process_peak_MiB=mod.audit.peak_mib(),duration_s=round(time.monotonic()-t0,4))
                return q
            yield scan

def main():
    import argparse
    p=argparse.ArgumentParser()
    p.add_argument('inputs',nargs='+',type=Path)
    p.add_argument('--output',type=Path,default=HERE)
    a=p.parse_args()
    work=HERE.parents[1]
    if work not in a.output.resolve().parents: p.error('Use an E03 subfolder')
    a.output.mkdir(exist_ok=True,parents=True)
    with session() as scan:
        for path in a.inputs:
            if work not in path.resolve().parents: p.error('Use an E03 NPZ')
            with np.load(path,allow_pickle=False) as z: q=scan(z['V'],z['F'])
            q['input_name']=path.name
            out=a.output/(path.stem+'-geometry.json')
            out.write_text(json.dumps(q,ensure_ascii=False,allow_nan=False,indent=1)+'\n')
            print(out.name,q['ok'],q['issues'],q.get('all_intersections'),q['duration_s'],flush=True)
if __name__=='__main__': main()
