"""Run using Blender -b --factory-startup --python-exit-code 1 --python qa/mesh/test_geometry.py"""
import json
from pathlib import Path
import sys
import tempfile
import time

import bpy
from mathutils.bvhtree import BVHTree
import numpy as np

sys.dont_write_bytecode = True
here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent.parent / 'src'))
from geometry_qa import inspect_body, _box_pairs, _triangle_contacts, EPS


def run():
    tests = []
    seed = np.random.default_rng(121)
    # Odd-sized levels and duplicate Morton keys, compared with exhaustive boxes.
    for n in (2, 3, 7, 16, 93, 315):
        lo = seed.uniform(-1, 1, (n, 3))
        hi = lo + seed.uniform(.1, .8, (n, 3))
        lo[1], hi[1] = lo[0], hi[0]
        exhaustive = ((lo[:, None] <= hi[None] + EPS) & (hi[:, None] + EPS >= lo[None])).all(2)
        reference = set(zip(*np.where(np.triu(exhaustive, 1))))
        generated = [(min(a, b), max(a, b)) for x,y in _box_pairs(lo, hi) for a,b in zip(x,y)]
        assert len(generated) == len(reference) and set(generated) == reference
    tests.append(dict(case='AABB_exhaustive', sizes=[2, 3, 7, 16, 93, 315]))
    # Non-coplanar independent check using Blender's native BVH.
    pts = seed.random((96*3, 3))
    faces = np.arange(len(pts)).reshape(-1,3)
    bvh = BVHTree.FromPolygons(pts.tolist(), faces.tolist(), all_triangles=True)
    native = {(min(a,b),max(a,b)) for a,b in bvh.overlap(bvh) if a!=b}
    a, b = np.triu_indices(len(faces), k=1)
    hit, _, _, _ = _triangle_contacts(pts[faces[a]],pts[faces[b]])
    ours = {(a[i],b[i]) for i in hit}
    assert native == ours, (len(native), len(ours), native ^ ours)
    tests.append(dict(case='independent_native_BVH', pairs=len(a), matches=len(ours)))

    def test(name, vertices, faces, check, scale=(1,1,1), levels=0, hidden=False):
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(vertices, [], faces)
        mesh.update()
        obj = bpy.data.objects.new(name, mesh)
        bpy.context.scene.collection.objects.link(obj)
        obj.scale = scale
        obj.location = (0.125, -.25, .5)
        if levels:
            mod = obj.modifiers.new('Reference', 'SUBSURF')
            mod.levels = mod.render_levels = levels
        obj.hide_viewport = hidden
        start = time.perf_counter()
        with tempfile.TemporaryDirectory(dir=here) as folder:
            path = Path(folder) / 'test.json'
            result = inspect_body(obj, path)
            report = json.loads(path.read_text(encoding='utf-8'))
        elapsed = round(time.perf_counter()-start,3)
        assert result['ok'] == report['ok']
        assert check(report), (name, result, report['base']['locations'])
        base, ev = report['base'], report['evaluated']
        tests.append(dict(case=name, base_issues=base['issues'], evaluated_issues=ev['issues'], evaluated_triangles=ev['triangles'],
                          evaluated_contacts=ev['self_intersections'], time_s=elapsed))
        if name == 'subdivision_6':
            (here / 'test_cube.json').write_text(json.dumps(report, indent=2, ensure_ascii=False)+'\n', encoding='utf-8')
        bpy.data.objects.remove(obj, do_unlink=True)
        bpy.data.meshes.remove(mesh)

    box = [(0.,0.,0.), (1.,0.,0.), (1.,1.,0.), (0.,1.,0.),
           (0.,0.,1.), (1.,0.,1.), (1.,1.,1.), (0.,1.,1.)]
    shell = [(3,2,1,0), (4,5,6,7), (0,1,5,4), (1,2,6,5), (2,3,7,6), (3,0,4,7)]
    test('closed_scaled', box, shell, lambda r: r['ok'] and r['base']['signed_volume_BU3'] == 24
         and np.allclose(r['base']['uniform_volume_center_BU'], [1.125,1.25,2.5]), (2,3,4))
    test('hole', box, shell[1:], lambda r: not r['ok'] and r['base']['boundary_edges']==4)
    test('one_flip', box, [shell[0][::-1], *shell[1:]], lambda r: not r['ok'] and r['base']['inconsistent_winding_edges']==4)
    test('inside_out', box, [f[::-1] for f in shell], lambda r: not r['ok'] and r['base']['signed_volume_BU3']==-1)
    test('reflection', box, shell, lambda r: not r['ok'] and r['base']['signed_volume_BU3']==-1, (-1,1,1))
    test('degenerate', [box[1], *box[1:]], shell, lambda r: not r['ok'] and r['base']['degenerate_triangles']>0
         and r['base']['duplicate_vertices']==1 and r['base']['zero_length_edges']==1)
    test('edge_multiuse', box, shell + [shell[0]], lambda r: not r['ok'] and r['base']['overfull_edges']==4)
    test('pinched_vertex', box + (np.array(box[1:]) + 1).tolist(),
         shell + [tuple(6 if i==0 else i+7 for i in f) for f in shell],
         lambda r: not r['ok'] and r['base']['nonmanifold_vertices']==1 and r['base']['components']==1)
    two_shells = shell + [tuple(i+8 for i in f) for f in shell]
    test('detached_shell', box + (np.array(box)+2).tolist(), two_shells,
         lambda r: not r['ok'] and r['base']['components']==2 and r['base']['self_intersections']==0)
    test('crossed_shell', box + (np.array(box)+[.25,.5,.75]).tolist(), two_shells,
         lambda r: not r['ok'] and r['base']['strict_crossings']>0)
    tri = [(0,0,0),(1,0,0),(0,1,0)]
    pair = [(0,1,2),(3,4,5)]
    test('coplanar_miss', tri+[(.75,.75,0),(1,.75,0),(.75,1,0)], pair,
         lambda r: r['base']['candidate_pairs_checked']==1 and r['base']['self_intersections']==0)
    test('coplanar_overlap', tri+[(.25,.25,0),(.5,.25,0),(.25,.5,0)], pair,
         lambda r: r['base']['coplanar_overlaps']==1 and r['base']['locations']['self_intersections'][0]['point_BU'] is not None)
    test('coplanar_edge_touch', tri+[(.25,.75,0),(.75,.25,0),(1,1,0)], pair,
         lambda r: r['base']['coplanar_contacts']==1 and r['base']['coplanar_overlaps']==0)
    test('two_cutting_planes_endpoint_only', tri+[(.5,.5,-1),(.5,.5,1),(1.5,.5,0)], pair,
         lambda r: r['base']['other_contacts']==1 and r['base']['strict_crossings']==0
         and np.allclose(r['base']['locations']['self_intersections'][0]['point_BU'], [.625,.25,.5]))
    test('coincident_position_distinct_indices', tri+[(0,0,0),(0,0,1),(-1,-1,0)], pair,
         lambda r: r['base']['other_contacts']==1)
    test('shared_index', tri+[(0,0,1),(-1,-1,0)], [(0,1,2),(0,3,4)],
         lambda r: r['base']['self_intersections']==0)
    test('cross', tri+[(.25,.25,-1),(.25,.25,1),(.75,.25,-1)], pair,
         lambda r: r['base']['strict_crossings']==1 and r['base']['locations']['self_intersections'][0]['point_BU'] is not None)
    test('subdivision_6', box, shell, lambda r: r['ok'] and r['evaluated']['triangles']==49152, (.35,.5,.95), 6)
    test('hidden_subdivision', box, shell, lambda r: not r['ok'] and
         'unexpected_subdivision_level' in r['evaluated']['issues'], levels=2, hidden=True)
    result = dict(source='synthetic fixtures only', blender=bpy.app.version_string, passed=len(tests), tests=tests)
    (here / 'selftest.json').write_text(json.dumps(result, indent=2)+'\n', encoding='utf-8')
    print('PASS',len(tests),'cases',tests[-1])


if __name__ == '__main__':
    run()
