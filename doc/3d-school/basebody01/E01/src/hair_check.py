"""Read-only E01 head, hair and neckline checks in the active Blender scene.

Use check(head, {"body": body, "shirt": shirt}, out=path). For a split body,
use e.g. {"body": [torso, neck], "shirt": [top, collar]}. Body/neck are
skin layers; a skin seam is intentional only with those two keys.
All meshes are evaluated in scene coordinates, in BU. Only apply_fit()
adds a shape key, and only to an independent working copy.
"""
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path
import hashlib
import importlib.util
import json
import shutil
import tempfile
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
A02 = ROOT.parents[1] / 'assembly02' / 'research'
A03 = ROOT.parents[1] / 'assembly03'
LOCKS = A02 / 'locks'
GUIDES = LOCKS / 'guides2.npz'
STUDY = ROOT / 'research' / 'hair'
SIDES = (('R', -1), ('L', 1))
NODES21 = (0,2,4,6,9,13,18,24,29,34,40,46,50,54,58,61,65,69,73,76,78,80)
SKIN = {'body', 'neck'}


def _digest(path):
    with Path(path).open('rb') as f:
        return hashlib.sha256(f.read()).hexdigest()


def _hash(arr):
    return hashlib.sha256(np.ascontiguousarray(arr).view(np.uint8)).hexdigest()


def _save(out, report):
    if out is not None:
        out = Path(out)
        out.parent.mkdir(exist_ok=True, parents=True)
        out.write_text(json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False)+'\n')
    return report


@lru_cache(None)
def _geom():
    # The A02 wrapper builds a dylib beside its source; run a disposable copy.
    source = A02 / 'collision'
    with tempfile.TemporaryDirectory(prefix='e01-hair-bvh-') as tmp:
        for name in ('geom.py', 'tri.cpp'):
            shutil.copyfile(source / name, Path(tmp) / name)
        spec = importlib.util.spec_from_file_location('e01_hair_bvh', Path(tmp) / 'geom.py')
        lib = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(lib)
        return lib


def _arr(elements, field, count=3, dtype=np.float32):
    values = np.empty(len(elements) * count, dtype=dtype)
    elements.foreach_get(field, values)
    return values.reshape(-1, count)


def _mesh(obj):
    mesh = obj.data
    xyz = _arr(mesh.vertices, 'co')
    if len(mesh.loops) == 3 * len(mesh.polygons):
        faces = _arr(mesh.loops, 'vertex_index', 1, np.int32).reshape(-1,3)
    else:
        mesh.calc_loop_triangles()
        faces = _arr(mesh.loop_triangles, 'vertices', 3, np.int32)
    m = np.array(obj.matrix_world, dtype=float)
    return xyz @ m[:3,:3].T + m[:3,3], faces, xyz


def _uv_mask(head, expected):
    import bpy
    # Sample at the same UV centroids as the A02 reference check. Avoid
    # constructing 4.8M UV centroids and 4.8M pixel indices simultaneously.
    mesh = head.data
    uv = _arr(mesh.uv_layers.active.uv, 'vector', 2)
    uvhash = _hash(uv)
    region = next((n.image for m in mesh.materials if m and m.node_tree
                   for n in m.node_tree.nodes if n.type == 'TEX_IMAGE' and n.image
                   and 'Regions' in n.image.name), None)
    if region is None:
        region = next(i for i in bpy.data.images if 'Regions' in i.name and i.packed_file)
    regionhash = hashlib.sha256(region.packed_file.data).hexdigest() if region.packed_file else None
    w,h = region.size
    pixels = np.empty((h,w,4),'f')
    region.pixels.foreach_get(pixels.ravel())
    corners = uv.reshape(-1,3,2)
    mask = np.empty(len(corners), bool)
    for begin in range(0,len(corners),200000):
        u,v = np.floor(corners[begin:begin+200000].mean(1)*[w,h]).astype(np.int32).T
        mask[begin:begin+len(u)] = pixels[v%h,u%w,0] > .5
    reference = next(v for k,v in expected['images'].items() if 'Regions' in k)
    return mask, uvhash, regionhash, regionhash == reference['sha256']


def _compact(xyz, faces):
    used = np.zeros(len(xyz),bool)
    used[faces] = True
    index = np.cumsum(used, dtype=np.int32)-1
    return xyz[used], index[faces]


def _merge(parts):
    v,f,n = [],[],0
    for xyz,faces in parts:
        if not len(faces): continue
        v.append(xyz)
        f.append(faces+n)
        n += len(xyz)
    if not v: raise ValueError('No triangles in surface group')
    return np.concatenate(v), np.concatenate(f)


def _surfaces(surfaces, graph):
    meshes, info = {}, {}
    for label, items in surfaces.items():
        if not isinstance(items,(tuple,list)):
            items = [items]
        parts, data = [],[]
        for item in items:
            obj = item.evaluated_get(graph)
            v,f,_ = _mesh(obj)
            data.append(dict(name=item.name, triangles=len(f), zmax_BU=float(v[:,2].max()),
                             xyz_world_sha256=_hash(v), triangles_sha256=_hash(f),
                             subdivisions=[[mod.name,mod.levels,mod.render_levels] for mod in obj.modifiers
                                           if mod.type == 'SUBSURF']))
            parts.append((v,f))
        meshes[label] = _merge(parts)
        info[label] = data
    return meshes, info


def _R(angles):
    p,r = angles.T
    a,b,c,d = np.cos(p),np.sin(p),np.cos(r),np.sin(r)
    return np.array([[a,a*0,-b],[-d*b,c,-d*a],[c*b,d,c*a]]).transpose(2,0,1)


def _frames21(C,R,ds,nodes=NODES21):
    # Hermite interpolation by material arclength. Convert *angles*, never
    # linearly interpolate rigid frame matrices over decimated segments.
    ids = np.array(nodes,int)
    arclength = np.r_[0.,np.cumsum(ds)]
    s = arclength[ids]
    values = np.column_stack([C, np.arctan2(-R[:,0,2],R[:,0,0]), np.arctan2(R[:,2,1],R[:,1,1])])[ids]
    grad = np.gradient(values,s,axis=0,edge_order=2)
    j = np.clip(np.searchsorted(s,arclength)-1,0,len(s)-2)
    h = (s[j+1]-s[j])[:,None]
    t = (arclength-s[j])[:,None]/h
    z = (values[j]+t*t*(3.-2.*t)*(values[j+1]-values[j])
         +h*t*(1.-t)*((1.-t)*grad[j]-t*grad[j+1]))
    return z[:,:3], _R(z[:,3:])


def _replay(C,R,i,t,offset):
    def at(j):
        return C[j]+np.einsum('nij,nj->ni',R[j],offset)
    return (1.-t)*at(i)+t*at(i+1)


@lru_cache(None)
def _data():
    sha = _digest(GUIDES)
    if sha != json.loads((LOCKS/'loads2.json').read_text())['sha256']['guides2.npz']:
        raise ValueError('A02 guides fingerprint mismatch')
    with np.load(GUIDES) as g:
        return dict(g)


def guides_check(vertices=None, fitted=None):
    """Probe all 289422 points, static guide fidelity and segment lengths."""
    data = _data()
    solution = json.loads(Path(fitted).read_text()) if fitted else None
    report = dict(sha256=_digest(GUIDES), source='assembly02/research/locks/guides2.npz',
                  solution=Path(fitted).name if fitted else 'A03 school rest pose',
                  vertices=len(data['ids']), nodes21=list(NODES21),
                  note='Static interpolation errors only. Dense guides retain separate unloaded and loaded poses.')
    for side,sign in SIDES:
        take = data['labels'] == sign
        i = data['interval'][take].astype(np.int32)
        t = data['fraction'][take,None].astype(float)
        offset = data['offset_BU'][take].astype(float)
        C,R = data[side+'_guide'],data[side+'_frames']
        if solution:
            C,R = (np.array(solution[side][key]) for key in ('guide_BU','frames'))
        rest, ds = data[side+'_rest'],data[side+'_segment_BU']
        exact = _replay(C,R,i,t,offset)
        ref = dict(vertices=int(take.sum()), guides=len(C), segments=len(ds),
                   mass_sum=float(data[side+'_mass'].sum()),
                   root_displacement_BU=float(np.linalg.norm(C[0]-rest[0])),
                   max_relative_strain=float(abs(np.linalg.norm(np.diff(C,axis=0),axis=1)/ds-1.).max()),
                   length_BU=float(ds.sum()), tip_BU=C[-1].tolist())
        if vertices is not None:
            v = vertices[data['ids'][take]]
            ref['replay_to_mesh_max_BU'] = float(np.linalg.norm(exact-v,axis=1).max())
        for n, idx in [(8,range(0,81,10)), (21,NODES21)]:
            Ct,Rt = _frames21(C,R,ds,idx)
            error = np.linalg.norm(_replay(Ct,Rt,i,t,offset)-exact,axis=1)
            ref['max_error_%s_BU'%n] = float(error.max())
        report[side] = ref
    return report


def _cross_edges(edges, polys):
    u,v,w = polys.transpose(1,0,2)
    normal = np.cross(v-u,w-u)
    a = ((edges-u[:,None])*normal[:,None]).sum(-1)
    b = a[:,[1,2,0]]
    i,j = np.nonzero(a*b < 0.)
    t = (a[i,j]/(a[i,j]-b[i,j]))[:,None]
    p = edges[i,j]+t*(edges[i,(j+1)%3]-edges[i,j])
    tri = polys[i]
    test = np.cross(tri[:,[1,2,0]]-tri, p[:,None]-tri)
    inside = ((test*normal[i,None]).sum(-1) >= -1.e-12*(normal[i]**2).sum(-1)[:,None]).all(1)
    return i[inside],p[inside]


def _seam(a,b):
    """Recover skin/skin intersection chains. Preserve open endpoints for QA."""
    pts,adj = defaultdict(dict),defaultdict(set)
    for edges, polys in ((a,b),(b,a)):
        indices,xyz = _cross_edges(edges,polys)
        for i,key,p in zip(indices,np.rint(xyz*1.e10).astype(np.int64),xyz):
            pts[i][tuple(key)] = p
    endpoints = {}
    for p in pts.values():
        if len(p)!=2: continue
        x,y = p
        adj[x].add(y)
        adj[y].add(x)
        endpoints.update(p)
    todo, groups = set(adj), []
    while todo:
        stack = [todo.pop()]
        connected,arclength = [],0.
        while stack:
            x = stack.pop()
            connected.append(endpoints[x])
            for y in adj[x]:
                arclength += .5*np.linalg.norm(endpoints[x]-endpoints[y])
                if y in todo:
                    stack.append(y)
                    todo.remove(y)
        groups.append(dict(points=len(connected),length_BU=float(arclength),
                           min_xyz=np.min(connected,0).tolist(),max_xyz=np.max(connected,0).tolist()))
    deg = Counter(map(len,adj.values()))
    bad = len(a)-sum(len(x)==2 for x in pts.values())
    return dict(pairs=len(a), points=len(adj), degree_histogram=dict(deg), irregular_pairs=bad,
                components=groups, single_loop=len(groups)==1 and set(deg)=={2} and bad==0)


def _ear_window(parts):
    """Exclude long locks and clothing. Inspect the projected window at 12 angles."""
    x0,x1,z0,z1 = .024,.037,.966,.991
    step = .00005
    angles = (90,-90,87.5,-87.5,92.5,-92.5,95,-95,100,-100,105,-105)
    slopes = 1./np.tan(np.deg2rad(angles))
    # Reject only triangles entirely outside the window over *all* 12 angles.
    tri = []
    for v,f in parts:
        reach = abs(v[:,1])*max(abs(slopes))
        keep = ((v[:,2]>=z0)[f].any(1) & (v[:,2]<z1)[f].any(1)
                & (v[:,0]+reach>=x0)[f].any(1) & (v[:,0]-reach<=x1)[f].any(1))
        tri.append(v[f[keep]])
    tri = np.concatenate(tri)
    lo,hi = tri[:,:,2].min(1),tri[:,:,2].max(1)
    results = {str(a): dict(slices_with_aperture=0,largest_gap_BU=0.) for a in angles}
    zs = np.arange(z0+step/2,z1,step)
    for z in zs:
        t = tri[(lo<=z)&(hi>z)]
        flat = t[:,:,2]<=z
        i,j = np.where(flat!=flat[:,[1,2,0]])
        p,q = t[i,j],t[i,(j+1)%3]
        section = (p+(q-p)*((z-p[:,2])/(q[:,2]-p[:,2]))[:,None]).reshape(-1,2,3)
        for k,c in zip(angles,slopes):
            x = section[:,:,0]-c*section[:,:,1]
            low,high = np.minimum(x[:,0],x[:,1]),np.maximum(x[:,0],x[:,1])
            ids = np.flatnonzero((low<x1)&(high>x0))
            ids = ids[np.argsort(low[ids])]
            gaps = np.r_[low[ids],x1]-np.maximum.accumulate(np.r_[x0,high[ids]])
            maximum = float(gaps.max())
            if maximum>1e-8:
                r=results[str(k)]
                r['slices_with_aperture'] += 1
                r['largest_gap_BU'] = max(maximum,r['largest_gap_BU'])
                r.setdefault('first_gap_Z_BU',float(z))
    return dict(window_xz_BU=[x0,x1,z0,z1],slices_per_angle=len(zs),step_BU=step,
                projections=results, failed_slices=sum(v['slices_with_aperture'] for v in results.values()))


def _contact(head_groups, layers, head_no_locks, coverage):
    Mesh = _geom().Mesh
    bs = {k: Mesh(*m) for k,m in layers.items()}
    details = {}
    intersections = 0
    seam = []
    for label,(v,f) in head_groups.items():
        tree = Mesh(v,f)
        records = {}
        for layer,other in bs.items():
            if label=='face' and layer in SKIN:
                r,pairs = tree.check(other,contact_cap=20000)
                if len(pairs)!=r['contacts']:
                    r,pairs = tree.check(other,contact_cap=r['contacts'])
                if len(pairs):
                    v2,f2 = layers[layer]
                    i,j = pairs[:,:2].astype(np.int32).T
                    seam.append((v[f[i]],v2[f2[j]]))
            else:
                r = tree.check(other)
                intersections += r['contacts']
            if label in ('L','R'):
                r.update(tree.xgap(other))
            records[layer] = r
        details[label] = records
        del tree
    chain = (_seam(*(np.concatenate(parts) for parts in zip(*seam))) if seam
             else dict(pairs=0,single_loop=False))
    ret = dict(contacts=details,skin_seam=chain,unexpected_contact_pairs=intersections)
    if coverage:
        ret['ear'] = _ear_window([head_no_locks]+[m for k,m in layers.items() if k in SKIN])
    return ret


def _other_head(v,f,locks):
    # Self-contacts at shared UV or neighboring points are excluded exactly as
    # in A02. All other triangles whose bounding boxes can meet are included.
    Mesh = _geom().Mesh
    a,fa = _compact(v,f[locks])
    active = Mesh(a,fa)
    first = active.check(active, ignore_shared=True, overlap_only=True)
    lo,hi = a.min(0)-1.e-10,a.max(0)+1.e-10
    keep = ~locks
    for axis in range(3):
        keep &= (v[:,axis]>=lo[axis])[f].any(1)&(v[:,axis]<=hi[axis])[f].any(1)
    other = Mesh(*_compact(v,f[keep]))
    second = active.check(other,ignore_shared=True,overlap_only=True)
    return dict(long_lock_self=first,lock_to_head=second,other_head_candidates=int(keep.sum()),
                contacts=first['contacts']+second['contacts'])


def check(head, surfaces, out=None, *, fitted=None, coverage=True):
    """Run against the current depsgraph without changing materials or geometry.

    If a new sportswear equilibrium has already been applied to the head copy,
    pass its solution JSON as 'fitted'. Otherwise the nominal A03 guide is used.
    """
    import bpy
    graph = bpy.context.evaluated_depsgraph_get()
    layers,info = _surfaces(surfaces,graph)
    ref = json.loads((A03/'qa/reopened.json').read_text())
    refmesh = next(v for k,v in ref['meshes'].items() if 'D02' in k)
    obj = head.evaluated_get(graph)
    v,f,co = _mesh(obj)
    if _hash(f) != refmesh['triangle_indices']:
        raise ValueError('Head topology/order differs from A03, rebuild hair attachment before using locked indexes.')
    uv_hair,uvhash,regionhash,region_ok = _uv_mask(obj,ref)
    hair_faces = np.load(LOCKS/'mask.npz')['fi']
    locks = np.zeros(len(f),bool)
    locks[hair_faces] = True
    left = v[f[:,0],1]>0
    groups = {}
    for name,mask in (('L',locks&left), ('R',locks&~left), ('hair',uv_hair&~locks), ('face',~uv_hair&~locks)):
        groups[name] = _compact(v,f[mask])
    report = dict(
        scene=bpy.context.scene.name, head=head.name, head_triangles=len(f),
        layers=info,
        coordinate_frame='A03 world BU +X front +Y left +Z up',
        method='A02 double-precision triangle BVH, tolerance 1e-10 BU. Positive X projected gaps require hair in front.',
        triangle_kernel_sha256=_digest(A02/'collision/tri.cpp'),
        groups={k:len(arr[1]) for k,arr in groups.items()},
        long_lock_triangles_excluded_from_aperture=len(hair_faces),
        region_sha256=regionhash,
        region_unchanged=region_ok,
        lock_outside_hair_region=int(np.count_nonzero(~uv_hair[hair_faces])),
        UV_unchanged=uvhash==refmesh['uv']['UVMap']['sha256'],
        head_topology_unchanged=True,
        head_local_xyz_unchanged=_hash(co)==refmesh['xyz'],
        world_matrix=np.asarray(obj.matrix_world).tolist(),
        guides=guides_check(v,fitted),
    )
    if head.data.shape_keys:
        basis = _arr(head.data.shape_keys.reference_key.data,'co')
        changed = np.any(basis!=co,axis=1)
        allowed = np.zeros(len(basis),bool)
        allowed[_data()['ids']] = True
        report['A03_basis_unchanged'] = _hash(basis)==refmesh['xyz']
        report['shape_key_changed_vertices'] = int(changed.sum())
        report['changed_outside_locks'] = int(np.count_nonzero(changed&~allowed))
    else:
        report['A03_basis_unchanged'] = report['head_local_xyz_unchanged']
        report['changed_outside_locks'] = 0
    report['ear_and_hair_intersections'] = _other_head(v,f,locks)
    report.update(_contact(groups,layers,_compact(v,f[~locks]),coverage))
    if fitted:
        fit = json.loads(Path(fitted).read_text())
        report['solution_sha256'] = _digest(fitted)
        report['fit_surfaces_unchanged'] = {k: bool(k in layers and
            _hash(layers[k][0]) == target['xyz_world_sha256']
            and _hash(layers[k][1]) == target['triangles_sha256'])
            for k,target in fit['targets'].items()}
        report['contact_layer_checks'] = {
            side: abs(min(r['distance_BU'] for r in report['contacts'][side].values())-fit['clearance_BU'])<1.e-7
            for side,_ in SIDES}
    report['static_geometry_ok'] = bool(
        report['unexpected_contact_pairs']==0 and report['skin_seam']['single_loop']
        and report['A03_basis_unchanged'] and report['changed_outside_locks']==0
        and report['ear_and_hair_intersections']['contacts']==0
        and (not fitted or all(report['contact_layer_checks'].values()))
        and report['UV_unchanged'] and region_ok and not report['lock_outside_hair_region']
        and (not coverage or report['ear']['failed_slices']==0)
        and max(report['guides'][side]['replay_to_mesh_max_BU'] for side,_ in SIDES)<2e-7
        and all(val.get('x_gap_BU',1.)>0 for key in ('R','L') for val in report['contacts'][key].values())
    )
    print('E01 hair/neck:',report['static_geometry_ok'],'unplanned pairs',report['unexpected_contact_pairs'],
          'single loop',report['skin_seam']['single_loop'],'gaps',report.get('ear',{}).get('failed_slices'),
          'nearest R/L',*[min(r['distance_BU'] for r in report['contacts'][k].values()) for k,_ in SIDES],flush=True)
    return _save(out,report)

FIT = STUDY / 'sports_K.json'
SHAPE = 'E01 · 运动服双鬓静力平衡'


def export_surfaces(surfaces, out=ROOT/'work/support.npz'):
    """Only for the work copy. Must use the same subdivision as the renders."""
    import bpy
    graph = bpy.context.evaluated_depsgraph_get()
    meshes,info = _surfaces(surfaces,graph)
    np.savez(out, **{k+'_'+suffix:value for k,pair in meshes.items() for suffix,value in zip('vf',pair)})
    return info


def _fit_delta(fitted):
    g = _data()
    fit = json.loads(Path(fitted).read_text())
    if fit['source_guides_sha256'] != _digest(GUIDES):
        raise ValueError('Incompatible head guides')
    delta = np.zeros((len(g['ids']),3))
    for side,sign in SIDES:
        take = g['labels']==sign
        args = (g['interval'][take].astype(np.int32),g['fraction'][take,None].astype(float),
                g['offset_BU'][take].astype(float))
        r = fit[side]
        delta[take] = (_replay(np.array(r['guide_BU']),np.array(r['frames']),*args)
                       -_replay(g[side+'_guide'],g[side+'_frames'],*args))
    return g['ids'],delta


def apply_fit(head, fitted=FIT, value=1., name=SHAPE):
    """Add one reversible shape key to the independent E01 copy, preserving A03 Basis."""
    import bpy
    if head.library or head.data.library or (bpy.data.filepath and A03 in Path(bpy.data.filepath).resolve().parents):
        raise ValueError('Apply only to the appended head in a separate E01 working file')
    ref = json.loads((A03/'qa/reopened.json').read_text())
    refmesh = next(v for k,v in ref['meshes'].items() if 'D02' in k)
    xyz = _arr(head.data.vertices,'co')
    if _hash(xyz) != refmesh['xyz']:
        raise ValueError('Expected unchanged A03 head Basis before fitting')
    if head.data.shape_keys:
        keys = head.data.shape_keys
        if _hash(_arr(keys.reference_key.data,'co')) != refmesh['xyz']:
            raise ValueError('Basis changed before adding second variant')
        if name in keys.key_blocks:
            raise ValueError('Choose distinct names for each equilibrium key')
    if head.data.users>1:
        head.data = head.data.copy()
    m = np.array(next(v for k,v in ref['objects'].items() if 'D02' in k)['matrix'])
    idx,delta = _fit_delta(fitted)
    xyz[idx] = xyz[idx].astype(float)+delta @ np.linalg.inv(m[:3,:3]).T
    if not head.data.shape_keys:
        head.shape_key_add(name='Basis',from_mix=False)
    key = head.shape_key_add(name=name,from_mix=False)
    key.data.foreach_set('co',xyz.ravel())
    key.value = float(value)
    head.data.update()
    head['E01_fit_'+key.name] = _digest(fitted)
    head['E01_hair_reference'] = '各键全为 0 时为 A03 校服平衡。按运动服版本只开启一条平衡键。'
    head['E01_hair_guides'] = 'assembly02/research/locks/guides2.npz · *_rest 未加载重力'
    head.update_tag()
    bpy.context.view_layer.update()
    return key
