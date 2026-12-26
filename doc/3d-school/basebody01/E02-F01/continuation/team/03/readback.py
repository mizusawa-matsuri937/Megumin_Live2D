"""Independent R1/R2 static readback checks, restricted to the two foot slices."""
import os
import tempfile
import json
from check import HERE, load, local, topology, local_shape, triangle_validation, np
from check import _geom, dihedrals, free_gap, toes, digest


def gate_test(item,changed):
    # The shader's widest support is the edge band 0.992 +/- 0.094. The UV
    # interval along every triangle stays between the corner extrema.
    h,u,w = item['uvw'][item['f']].astype(float).transpose(2,0,1)
    def low(a):
        return np.maximum(0.,np.maximum(-np.max(a,axis=1),np.min(a,axis=1)))
    radius_bound = (low(h)**2.71+low(u)**2.71)**(1/2.71)
    mask = changed[item['f']].any(1)&(w.max(1)>0.)
    assert (radius_bound[mask] > 1.086).all()
    return dict(vertices_with_gate_moved=int((changed & (item['uvw'][:,2]>0)).sum()),
                moved_plate_vertices=int((changed & (item['nail'][:,0]>.35)).sum()),
                touched_triangles_with_nonzero_gate=int(mask.sum()),
                lower_radius_bound_on_touched_triangles=float(radius_bound[mask].min()),
                outermost_shader_radius=1.086)


def measure(s,Mesh):
    before = load('work/reopen',s)
    after = load('continuation/work/reopen',s)
    unchanged = ['ids','q','f','parent','faces']
    for key in unchanged:
        assert np.array_equal(after[key],before[key])
    for k in ('Basis','half','rod'):
        assert np.array_equal(after[k],after['v'])
    checked = unchanged + ['v','nail','uvw']
    for tag in ('chosen','selected'):
        candidate = load('continuation/work/'+tag,s)
        for key in checked:
            assert np.array_equal(candidate[key],after[key])
    change = (before['v']!=after['v']).any(1)
    a = local(before['v'],s)
    b = local(after['v'],s)
    assert not change[a[:,2]<=.0017].any()
    top,edges,adj,common,rows = topology(before['q'],len(b),a,b)
    shape = local_shape(before,a,b,adj,common,rows)
    plate = toes(before,after,b,edges)
    triangles = triangle_validation(before,after)
    web = shape['regions']['toe_webs']
    result = dict(r1_sha256=before['sha256'],r2_sha256=after['sha256'],
                  changed_points=top['changes'],matching_chosen_and_selected=checked,
                  unchanged_vs_r1=unchanged,shape_keys_match_after=['Basis','half','rod'],
                  movement_below_world_z_0197_BU=0.,plate_islands=plate['plate_islands'],
                  old_parameter_guard=gate_test(before,change),
                  new_parameter_guard=gate_test(after,change),
                  web_max_hinge_deg=web['hinge_deg_max'],web_max_warp_deg=web['warp_deg_max'],
                  web_p99_hinge_deg=web['hinge_deg_p99'],free_gap_BU=free_gap(after['v'],after,Mesh),
                  triangles=dihedrals(after['v'],after['f']),
                  face_vertex_normal_min_dot=triangles['min_face_vertex_normal_dot'],
                  xyz_sha256=digest(after['v']))
    return result


def main():
    tempfile.tempdir = os.environ['TMPDIR'] = str(HERE)
    with tempfile.TemporaryDirectory(dir=HERE) as tmp:
        os.environ['CLANG_MODULE_CACHE_PATH'] = tmp
        Mesh = _geom().Mesh
    d = {s:measure(s,Mesh) for s in 'LR'}
    (HERE/'readback.json').write_text(json.dumps(d,indent=2,allow_nan=False)+'\n')
    for s,m in d.items():
        print(s,m['changed_points'],m['free_gap_BU'],m['web_max_hinge_deg'],m['new_parameter_guard'])


if __name__ == '__main__':
    main()
