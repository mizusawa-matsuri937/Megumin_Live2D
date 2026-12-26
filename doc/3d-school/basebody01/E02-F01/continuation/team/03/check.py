"""Offline checks on the two additive passes, with both possible triangulations."""
import hashlib
import json
import os
import sys
import tempfile
from web import HERE, ROOT, load, local, topology, local_shape, patches, np
from audit import bilateral, toes, triangle_validation, angle, unit
from web_check import spans

# The project BVH wrapper compiles a disposable helper. Keep *all* of its
# source copies, cache and object files inside 03, never in the R1 tree.
sys.path.insert(0, str(ROOT.parent/'E01/src'))
from hair_check import _geom


def digest(arr):
    return hashlib.sha256(np.ascontiguousarray(arr)).hexdigest()


def dihedrals(v, f):
    a,b,c = v[f].astype(float).transpose(1,0,2)
    normal = unit(np.cross(b-a,c-a))
    i,j = f.ravel(), np.roll(f,-1,axis=1).ravel()
    key = np.minimum(i,j).astype('i8')*len(v) + np.maximum(i,j)
    order = np.argsort(key)
    _,first,counts = np.unique(key[order],return_index=True,return_counts=True)
    first = first[counts==2]
    fi,fj = order[first]//3,order[first+1]//3
    turn = angle(normal[fi],normal[fj])
    return dict(max_deg=float(turn.max()),above30=int((turn>30).sum()))


def free_gap(v, g, Mesh):
    # Match R1: adjacent rays only beyond the shared web and an extra margin.
    rays = patches(g)
    out = []
    for j,limit in enumerate((.08598,.08566,.08204,.07799)):
        f1,f2 = rays[j:j+2]
        a,b = (Mesh(v,f[v[f,0].min(1)>limit]) for f in (f1,f2))
        check = a.check(b)
        assert check['contacts'] == 0 and check['distance_BU'] > 0
        out.append(check['distance_BU'])
    return out


def summary(g,s,delta,Mesh):
    proposed = g['v'] + delta
    assert proposed.dtype == np.float32 and np.isfinite(proposed).all()
    assert np.array_equal(proposed-g['v'],delta)
    v = local(proposed,s)
    old = local(g['v'],s)
    q,f = g['q'],g['f']
    changed = (delta != 0).any(1)
    locked = (g['uvw'][:,2] > 0) | (g['nail'] != 0).any(1)
    contact = old[:,2] <= .0017
    assert not changed[locked | contact].any()
    assert np.array_equal(old.min(0),v.min(0)) and np.array_equal(old.max(0),v.max(0))
    width = float(np.ptp(v[v[:,0]>.064,1]))
    assert width == float(np.ptp(old[old[:,0]>.064,1]))
    top,edges,adj,central,rows = topology(q,len(v),old,v)
    shape = local_shape(g,old,v,adj,central,rows)
    plate = toes(g,g,v,edges)
    tri = triangle_validation(g,dict(v=proposed,f=f))
    collisions = {}
    for name,faces in [('readback_split',f),('diagonal_02',q[:,[0,1,2,2,3,0]].reshape(-1,3)),
                       ('diagonal_13',q[:,[1,2,3,1,3,0]].reshape(-1,3))]:
        mesh = Mesh(proposed,faces)
        test = mesh.check(mesh,ignore_shared=True,overlap_only=True)
        assert not test['contacts']
        collisions[name] = test
    levels = np.arange(.064,.101,.0000625)
    span = np.abs(spans(v,f,0,levels)-spans(old,f,0,levels))
    web = shape['regions']['toe_webs']
    return dict(vertices=len(v),quads=len(q),triangles=tri['triangles'],
                ids_sha256=digest(g['ids']),input_sha256=g['sha256'],delta_sha256=digest(delta),
                result_coordinates_sha256=digest(proposed),
                changes=top['changes'],peak_shift_BU=top['max_shift_BU'],
                protected_gate=int(locked.sum()),protected_support=int(contact.sum()),
                moved_protected=int(changed[locked | contact].sum()),
                forefoot_width_BU=width,forefoot_width_change_BU=0.,
                largest_change_on_lateral_side_BU=float(span[:,4].max()),
                largest_change_on_dorsum_BU=float(span[:,5].max()),
                max_quad_dihedral_deg=shape['max_hinge_deg'],max_quad_warp_deg=shape['max_warp_deg'],
                toe_web_p99_hinge_deg=web['hinge_deg_p99'],toe_web_max_hinge_deg=web['hinge_deg_max'],
                toe_web_max_warp_deg=web['warp_deg_max'],actual_tri_dihedrals=dihedrals(proposed,f),
                max_normal_rotation_vs_R1_deg=shape['max_rotation_vs_E02_deg'],
                min_area_ratio=shape['min_area_ratio'],max_area_ratio=shape['max_area_ratio'],
                min_area_either_split_BU2=shape['min_alt_triangle_area_BU2'],
                reversed_corner_triangles=shape['alternate_flip_count'],corners=shape['all_four_corners'],
                shared_points_per_web=plate['shared_vertices_per_adjacent_pair'],
                plate_islands=plate['plate_islands'],free_gap_BU=free_gap(proposed,g,Mesh),
                self_contact_excluding_shared=collisions)


def main():
    os.environ['TMPDIR'] = str(HERE)
    tempfile.tempdir = str(HERE)
    with tempfile.TemporaryDirectory(dir=HERE) as tmp:
        os.environ['CLANG_MODULE_CACHE_PATH'] = tmp
        Mesh = _geom().Mesh
    data = {s:load('work/reopen',s) for s in 'LR'}
    report = {}
    for name in ('R1','web','refine','finish'):
        result = {}
        if name != 'R1':
            path = HERE/(name+'.npz')
            result['npz_sha256'] = hashlib.sha256(path.read_bytes()).hexdigest()
            with np.load(path,allow_pickle=False) as bundle:
                assert sorted(bundle.files)==['L','R']
                delta = {s:bundle[s] for s in 'LR'}
        else:
            delta = {s:np.zeros_like(g['v']) for s,g in data.items()}
        for s,g in data.items():
            item = summary(g,s,delta[s],Mesh)
            if name!='R1':
                baseline = report['R1'][s]
                tests = {key: (item[key] <= baseline[key]+1.e-7)
                         for key in ('max_quad_dihedral_deg','max_quad_warp_deg',
                                     'toe_web_p99_hinge_deg','toe_web_max_hinge_deg','toe_web_max_warp_deg')}
                for key in ('max_deg','above30'):
                    tests['triangles_'+key] = item['actual_tri_dihedrals'][key] <= baseline['actual_tri_dihedrals'][key]
                item['no_crease_regression'] = tests
                if name == 'finish':
                    assert all(tests.values()),(s,tests)
            print(name,s,item['actual_tri_dihedrals'],item['free_gap_BU'],item['toe_web_max_warp_deg'])
            result[s] = item
        current = {s:dict(g,v=g['v']+delta[s]) for s,g in data.items()}
        result['bilateral'] = bilateral(data,current)
        report[name] = result
    (HERE/'check.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')


if __name__=='__main__':
    main()
