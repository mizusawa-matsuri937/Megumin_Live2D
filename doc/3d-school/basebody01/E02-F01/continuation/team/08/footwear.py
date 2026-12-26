"""E02-F01 R2 footwear. These routines work in the caller's open scene only.

Use apply(body) once after new foot coordinates are in the mesh and keys.
After saving and reopening the independent file, run verify(body).
No function here opens, saves or copies a Blender file.
"""
from pathlib import Path
import hashlib, json, runpy
import numpy as np

HERE = Path(__file__).resolve().parent
R2 = HERE.parents[1]
F01 = R2.parent
COV = F01.parent / 'E02/research/coverage'
W = F01 / 'work'  # original E02 extraction, read-only
MODEL = R2 / 'model/Megumin_BaseBody_E02_F01_R2.blend'
SOCK = runpy.run_path(str(F01/'src/sock.py'))['resock']
SIDES = {'L': (1,1832,16), 'R': (-1,4584,32)}
MASKS = ('E02 Cover','E02 Guard')


def save(name, result):
    if Path(name).name != name or (HERE/name).resolve().parent != HERE:
        raise ValueError('Footwear reports must stay in continuation/team/08')
    (HERE/name).write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False)+'\n')
    return result


def digest(a):
    return hashlib.sha256(np.ascontiguousarray(a).view(np.uint8)).hexdigest()


def data_for(side):
    with np.load(W/f'{side}.npz') as d:
        return {k:d[k] for k in d.files}


def collar(side, shoe):
    """Use the exact subdivided shoe rim traced by E02. The shoe stays fixed."""
    with np.load(COV/'shoe_rims.npz') as r:
        ids = np.unique(r[side])
    assert len(ids)==224
    with np.load(W/'shoes.npz') as q:
        base=q[next(k for k in q.files if f'Court.{side} | Last ' in k and k.endswith('__v'))]
    if not np.array_equal(shoe,base):
        ids = runpy.run_path(str(HERE/'proof.py'))['correspondence'](base,shoe)[ids]
    pts = shoe[ids].astype(float)
    with np.load(COV/'edges.npz') as e:
        # These two loops can be listed in different orders.
        saved = e[f'shoe.{side}.collar']
    error = np.linalg.norm(pts[:,None]-saved[None,:], axis=2).min(1)
    assert float(error.max()) < 3.e-7, (side,'collar moved',error.max())
    return pts


def fields(side, v, f, rim, src):
    """Preserve every E02 non-shoe bit. Only withdraw unqualified shoe patches."""
    sign,offset,bit = SIDES[side]
    p = src['parent']+offset
    with np.load(COV/'rules.npz') as r:
        old = r['flags'][p,1:].astype('i')
    use = (old[:,0]&bit)!=0
    assert use.any() and not (old[:,0]&(bit>>2)).any()  # standalone socks fully protected
    a,b,c = v[f[use]].astype(float).transpose(1,0,2)
    n = np.cross(b-a,c-a)
    n /= np.linalg.norm(n,axis=1)[:,None]
    margin = np.sum(a*n,axis=1) - (n@rim.T).max(1)
    assert np.isfinite(margin).all()
    limit = float(rim[:,2].min())-.008
    z = v[f[use],2].max(1)
    fail = (margin<=.001)|(z>=limit)
    withdrawn = np.unique(p[use][fail])
    lost = np.isin(p,withdrawn)
    assert not np.any(lost & ~use)
    new = old.copy()
    new[lost,0] &= ~bit
    new[lost,1] |= bit
    assert not np.any(new[:,0]&new[:,1])
    assert np.array_equal(new[::2],new[1::2])
    assert np.array_equal(old[::2],old[1::2])
    assert np.array_equal((new^old)[lost], np.full((lost.sum(),2),bit))
    kept = ~lost[use]
    assert kept.any() and np.all(margin[kept]>.001) and np.all(z[kept]<limit)
    polys = src['faces'][::2]//2
    assert np.array_equal(src['faces'],np.repeat(polys*2,2)+np.arange(len(p))%2)
    rep = {
        'bit':bit,'rim_points':len(rim),'minimum_collar_z_BU':float(rim[:,2].min()),
        'max_eligible_z_exclusive_BU':limit,'threshold_exclusive_BU':.001,
        'E02_mask_quads':int(use.sum()//2),
        'old_admissions_below_threshold_triangles':int((margin<=.001).sum()),
        'old_admissions_crossing_inset_triangles':int((z>=limit).sum()),
        'old_min_plane_margin_on_this_shape_BU':float(margin.min()),
        'controls_protected_instead':withdrawn.tolist(),
        'withdrawn_quads':int(lost.sum()//2),'kept_quads':int(kept.sum()//2),
        'kept_min_plane_margin_BU':float(margin[kept].min()),
        'kept_max_z_BU':float(z[kept].max()),
        'standalone_sock_hidden':int(np.count_nonzero(new[:,0]&(bit>>2))//2),
        'guard_quads':int(np.count_nonzero(new[:,1]&bit)//2),
    }
    return polys,old[::2],new[::2],rep


def get_array(items,name,n=1,typ='i'):
    out = np.empty(n*len(items),dtype=typ)
    items.foreach_get(name,out)
    return out.reshape(-1,n) if n>1 else out


def world(ob):
    p = get_array(ob.data.vertices,'co',3,'f')
    t = np.asarray(ob.matrix_world,dtype=float)
    return (p@t[:3,:3].T+t[:3,3]).astype('f')


def pieces():
    import bpy
    gear = {o.name:o for o in bpy.context.scene.objects if o.get('E01_layer') in ('shoes','socks')}
    assert len(gear)==16
    with np.load(W/'shoes.npz') as d:
        assert set(gear)=={k[:-3] for k in d.files if k.endswith('__v')}
    return gear


def part(gear,side,label):
    return next(name for name in gear if f'Court.{side} | {label} ' in name)


def change_socks(gear):
    import bpy
    dg = bpy.context.evaluated_depsgraph_get()
    out = {}
    with np.load(W/'shoes.npz') as before:
        for side,(sign,offset,bit) in SIDES.items():
            key = part(gear,side,'Ankle')
            ob = gear[key]
            assert ob.data.users==1 and not ob.data.shape_keys
            assert len(ob.data.vertices)==5184
            # Reject applying the transformation twice.
            orig = world(ob.evaluated_get(dg))
            runpy.run_path(str(HERE/'proof.py'))['correspondence'](before[key+'__v'],orig)
            v = world(ob)
            w = SOCK(v,sign)
            inverse = np.linalg.inv(np.array(ob.matrix_world,dtype=float))
            x = np.ascontiguousarray(w@inverse[:3,:3].T+inverse[:3,3],dtype='f')
            ob.data.vertices.foreach_set('co', x.ravel())
            ob.data.update()
            assert np.max(np.abs(world(ob)-w))<1e-7
            d = np.linalg.norm(w-v,axis=1)
            assert d.max()>1.e-5 and d[v[:,2]<.065].max()<1e-7
            out[side] = {'name':key,'control_vertices':len(x),
                         'control_position_sha256':digest(world(ob)),
                         'moved_controls':int(np.count_nonzero(d>1e-7)),
                         'max_displacement_BU':float(d.max()),
                         'fixed_lower_joint_max_delta_BU':float(d[v[:,2]<.065].max())}
    bpy.context.view_layer.update()
    return out


def leg_data(body):
    """Read the actual Blender triangulation. Prove omitted triangles lie above footwear."""
    assert np.array_equal(np.array(body.matrix_world),np.eye(4))
    m = body.data
    v = get_array(m.vertices,'co',3,'f')
    f = get_array(m.loop_triangles,'vertices',3)
    out = {}
    low = v[:,2]<.19
    remaining = 0
    for lo in range(0,len(f),250000):
        remaining += int(np.count_nonzero(low[f[lo:lo+250000]].any(1)))
    for s in SIDES:
        d = data_for(s)
        ids = d['ids']
        face = f[d['faces']]
        indices = np.searchsorted(ids,face)
        assert np.array_equal(ids[indices],face)
        remaining -= int(np.count_nonzero(low[face].any(1)))
        out[s] = (v[ids],np.ascontiguousarray(indices,dtype='i'),d)
    assert remaining==0, ('unexpected additional triangles below 0.19 BU',remaining)
    return out


def plan(legs, shoes):
    result,patches = {},{}
    for side,(v,f,d) in legs.items():
        name = part(shoes,side,'Last')
        roi = collar(side,shoes[name][0])
        rows,old,new,r = fields(side,v,f,roi,d)
        patches[side] = (rows,old,new)
        result[side] = r
    return patches,result


def update_fields(body, patches, write=False):
    m = body.data
    report = {}
    for i,key in enumerate(MASKS):
        attr = m.attributes[key]
        assert attr.domain=='FACE' and attr.data_type=='INT'
        raw = get_array(attr.data,'value')
        for rows,old,new in patches.values():
            assert np.array_equal(raw[rows],(old if write else new)[:,i]), (key,'unexpected values')
            if write:
                raw[rows] = new[:,i]
        if write:
            attr.data.foreach_set('value',raw)
        report[key] = digest(raw)
    if write:
        m.update()
    return report


def apply(body, socks=True):
    """Run only on the in-memory working geometry, after Basis and keys are synchronized."""
    import bpy
    gear = pieces()
    controls = change_socks(gear) if socks else {}
    bpy.context.view_layer.update()
    graph = bpy.context.evaluated_depsgraph_get()
    last = {name:(world(o.evaluated_get(graph)),None) for name,o in gear.items() if ' | Last ' in name}
    legs = leg_data(body)
    changes,diagnostic = plan(legs,last)
    hashes = update_fields(body,changes,write=True)
    bpy.context.view_layer.update()
    assert hashes==update_fields(body,changes)
    print('F01 R2 SHOE MASK', [(s,d['kept_quads'],d['withdrawn_quads']) for s,d in diagnostic.items()],flush=True)
    return save('integration.json',dict(socks=controls,coverage=diagnostic,fields=hashes))


def evaluate_items():
    import bpy
    bpy.context.view_layer.update()
    graph = bpy.context.evaluated_depsgraph_get()
    out,records = {},{}
    for key,ob in pieces().items():
        sub = [m for m in ob.modifiers if m.type=='SUBSURF']
        assert len(sub)==1 and sub[0].show_render and sub[0].show_viewport
        assert sub[0].levels == sub[0].render_levels
        ev = ob.evaluated_get(graph)
        v = world(ev)
        f = get_array(ev.data.loop_triangles,'vertices',3)
        assert float(v[:,2].max()) < .15 and len(v)>len(ob.data.vertices)
        out[key] = (v,f)
        records[key] = dict(control_count=len(ob.data.vertices),evaluated_vertices=len(v),
                            triangles=len(f),level=sub[0].levels,render_level=sub[0].render_levels,
                            control_position_sha256=digest(world(ob)),positions_sha256=digest(v),
                            triangles_sha256=digest(f))
    return out,records


def test_switches(body):
    """Evaluate the actual Geometry Nodes modifier. Always restore both switches."""
    import bpy
    mod = body.modifiers[0]
    assert mod.type=='NODES' and not mod.show_render and not mod.show_viewport
    socket = mod.properties.inputs[body['mask_socket']]
    assert socket['value']==0
    mesh = body.data
    coverage = get_array(mesh.attributes[MASKS[0]].data,'value')
    guard = get_array(mesh.attributes[MASKS[1]].data,'value')
    assert not np.any(guard&coverage)
    assert not np.any(coverage&(4|8))
    assert not get_array(mesh.polygons,'hide',1,'?').any()
    hist = np.bincount(coverage,minlength=256)
    assert len(hist)==256
    expected = [int(hist[(np.arange(256)&k)!=0].sum()) for k in range(256)]
    n = len(mesh.polygons)
    assert expected[0]==expected[12]==0 and expected[60]==expected[48]
    corner_hash = digest(get_array(mesh.loops,'vertex_index'))
    xyz_hash = digest(get_array(mesh.vertices,'co',3,'f'))
    out = dict(initial_hidden=0,conflicts=0,counts_by_bit_value=expected,samples=[])
    del coverage,guard
    try:
        mod.show_viewport=True
        for bits in [0,12,16,32,60,63,255,0]:
            socket['value']=bits
            body.update_tag()
            bpy.context.view_layer.update()
            ev=body.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
            assert len(ev.polygons)==n-expected[bits] and not list(mod.node_warnings)
            assert not np.any(get_array(ev.attributes[MASKS[0]].data,'value')&bits)
            if bits==0:
                assert digest(get_array(ev.loops,'vertex_index'))==corner_hash
                assert digest(get_array(ev.vertices,'co',3,'f'))==xyz_hash
            out['samples'].append(dict(bits=bits,polygons=len(ev.polygons),hidden=expected[bits]))
            print('F01 R2 GATE',bits,expected[bits],flush=True)
            del ev
    finally:
        socket['value']=0
        mod.show_viewport=False
        body.update_tag()
        bpy.context.view_layer.update()
    assert not mod.show_viewport and not mod.show_render and socket['value']==0
    assert digest(get_array(body.data.loops,'vertex_index'))==corner_hash
    assert digest(get_array(body.data.vertices,'co',3,'f'))==xyz_hash
    out.update(restored=True,restored_corner_sha256=corner_hash,restored_vertex_sha256=xyz_hash)
    return out


def verify(body):
    """Full static verification, in the caller's newly reopened E02-F01 R2 scene."""
    import bpy
    path = Path(bpy.data.filepath)
    assert path.resolve()==MODEL.resolve(),path
    report = {'source':path.name,'blender':bpy.app.version_string,'passed':False}
    save('reopened.json',report)
    gear,records=evaluate_items()
    report['evaluated']=records
    graph=bpy.context.evaluated_depsgraph_get()
    legs=leg_data(body.evaluated_get(graph))
    changes,coverage=plan(legs,gear)
    report['coverage']=coverage
    hashes=update_fields(body,changes)
    report['fields']=hashes
    prior=json.loads((HERE/'integration.json').read_text())
    assert hashes==prior['fields'] and coverage==prior['coverage']
    for s,c in prior['socks'].items():
        assert c['control_position_sha256']==records[c['name']]['control_position_sha256']
    # Restoring only withdrawn shoe bits in RAM must reproduce E02's entire
    # original face-domain hashes. This checks the unrelated 7.6M faces too.
    old=json.loads((F01.parent/'E02/records/build.json').read_text())['fields']
    for i,key in enumerate(MASKS):
        raw=get_array(body.data.attributes[key].data,'value')
        for ids,before,after in changes.values():raw[ids]=before[:,i]
        assert digest(raw)==old[key], (key,'non-foot field drift')
        del raw
    report['all_other_cover_and_guard_bits_equal_E02']=True
    save('reopened.json',report)
    report['geometry']=runpy.run_path(str(HERE/'proof.py'))['check'](legs,gear,changes,True)
    save('reopened.json',report)
    assert report['geometry']['ok'], 'Inspect continuation/team/08/reopened.json'
    report['switches']=test_switches(body)
    report['passed']=True
    print('F01 R2 FOOTWEAR PASSED',flush=True)
    return save('reopened.json',report)
