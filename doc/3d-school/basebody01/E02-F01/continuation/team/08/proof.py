"""Independent footwear geometry, support points and static mask visibility.

Uses the project's existing E01 triangle BVH and E02 depth sampler in temporary
directories. All masks use exact triangles, not image or vertex approximations.
"""
from pathlib import Path
from contextlib import contextmanager
import ctypes, itertools, math, os, runpy, subprocess, sys, tempfile
import numpy as np

HERE = Path(__file__).resolve().parent
R2 = HERE.parents[1]
F01 = R2.parent
COV = F01.parent / 'E02/research/coverage'
W = F01/'work'  # original inputs, read-only


@contextmanager
def local_build():
    """Keep both E01's nested BVH build and clang temporary files in team/08."""
    keys = ('TMPDIR', 'TMP', 'TEMP', 'CLANG_MODULE_CACHE_PATH')
    env = {k:os.environ.get(k) for k in keys}
    previous = tempfile.tempdir, sys.dont_write_bytecode
    with tempfile.TemporaryDirectory(prefix='build-',dir=HERE) as tmp:
        try:
            tempfile.tempdir = tmp
            sys.dont_write_bytecode = True
            for k in keys[:3]:
                os.environ[k] = tmp
            os.environ[keys[3]] = str(Path(tmp)/'clang-cache')
            yield
        finally:
            tempfile.tempdir, sys.dont_write_bytecode = previous
            for k,value in env.items():
                if value is None:
                    os.environ.pop(k,None)
                else:
                    os.environ[k] = value


def correspondence(reference,current):
    """Subsurf may number edge points differently with a different thread count."""
    if np.array_equal(reference,current):
        return np.arange(len(reference),dtype='i')
    assert current.shape==reference.shape
    a,b = np.lexsort(reference.T),np.lexsort(current.T)
    assert np.array_equal(reference[a],current[b]),'shoe vertex positions changed'
    lookup = np.empty(len(reference),'i')
    lookup[a] = b
    return lookup


def canonical_triangles(f):
    # Preserve orientation. Only allow cyclic permutations and row changes.
    f = f[np.arange(len(f))[:,None],(f.argmin(1)[:,None]+np.arange(3))%3]
    return f[np.lexsort(f.T)]


def same_surface(ref_v,ref_f,v,f):
    if np.array_equal(ref_v,v) and np.array_equal(ref_f,f):
        return True
    ids = correspondence(ref_v,v)
    return np.array_equal(canonical_triangles(ids[ref_f]),canonical_triangles(f))


def support_points(v):
    v = np.asarray(v,dtype=float)
    k = int(np.argmin(v[:,2]))
    ground = v[v[:,2] <= .018010001]
    return {'lowest_xyz_BU':v[k].tolist(), 'minimum_z_BU':float(v[k,2]),
            'within_1e-5_BU':len(ground),
            'contact_center_BU':ground.mean(0).tolist() if len(ground) else None}


def footprint(v,f,parent):
    x = v[:,0]
    zones = {'heel':(-.03,.026),'arch':(.026,.055),'forefoot':(.055,.081),'tips':(.081,.13)}
    z = {k:support_points(v[(x>=a)&(x<b)]) for k,(a,b) in zones.items()}
    lateral = v[:,1]-.0667 if v[:,1].mean()>0 else -v[:,1]-.0674
    sole = (x>=.055)&(x<.075)
    z['medial_ball'] = support_points(v[sole&(lateral<-.004)])
    z['lateral_ball'] = support_points(v[sole&(lateral>.006)])
    arch = {}
    for at in (.030,.038,.045,.051):
        start = f.ravel()
        end = np.roll(f,-1,axis=1).ravel()
        keep = (x[start]<at)&(x[end]>=at)
        a,b = v[start[keep]].astype(float),v[end[keep]].astype(float)
        points = a+(b-a)*((at-a[:,0])/(b[:,0]-a[:,0]))[:,None]
        arch[str(at)] = float(points[:,2].min()-.018)
    toes = []
    for i in range(5):
        t = v[np.unique(f[(parent>=648+92*i)&(parent<740+92*i)])]
        tip = float(t[:,0].max())
        p = support_points(t[t[:,0]>tip-.0065])
        p['tip_x_BU'] = tip
        toes.append(p)
    return dict(ground_BU=.018,contact_tolerance_BU=.00001,regions=z,
                lowest_arch_clearance_by_x_BU=arch,distal_toes=toes)


@local_build()
def compile_probe():
    with tempfile.TemporaryDirectory(prefix='foot-',dir=HERE) as tmp:
        target = Path(tmp)/'depth.dylib'
        subprocess.run(['clang++','-std=c++17','-O3','-dynamiclib',str(COV/'depth.cpp'),'-o',str(target)],check=True)
        lib = ctypes.CDLL(str(target))
        p,n = ctypes.c_void_p,ctypes.c_int
        lib.probe.argtypes = [n,ctypes.c_double,p,p,n,p,n,p,n,p,n,p,p]
        lib.probe.restype = None
        return lib


def visibility(lib, v, f, shoe, eligible, old, res=1024):
    # Same 182 angular samples as E02. Foot shell alone; other garments cannot
    # artificially hide an opening. No screenshots or image files involved.
    v = np.ascontiguousarray(v,dtype='f8')
    f = np.ascontiguousarray(f,dtype='i4')
    shell = np.ascontiguousarray(shoe[0],dtype='f8')
    faces = np.ascontiguousarray(shoe[1],dtype='i4')
    relevant = v[np.unique(f[old])]
    center = (relevant.max(0)+relevant.min(0))*.5
    span = float(2.14*np.linalg.norm(relevant-center,axis=1).max())
    visible = np.zeros(len(f),'u1')
    seen = np.zeros(len(f),'u1')
    angles = [(a+5.25,b) for b in (0,25,-25,38,-38,54,-54,71,-71,80,-80,86,-86)
              for a in range(0,360,30)]+[(a,0) for a in range(0,360,15)]+[(0,90),(0,-90)]
    for a,b in angles:
        u,t = math.radians(a),math.radians(b)
        c,s,h,g = math.cos(u),math.sin(u),math.cos(t),math.sin(t)
        matrix = np.array([center,[-s,c,0],[-g*c,-g*s,h],[h*c,h*s,g]],'f8')
        lib.probe(res,span,matrix.ctypes.data,v.ctypes.data,len(v),f.ctypes.data,len(f),
                  shell.ctypes.data,len(shell),faces.ctypes.data,len(faces),
                  seen.ctypes.data,visible.ctypes.data)
    return dict(resolution=res,views=len(angles),skin_triangles=len(f),shoe_triangles=len(faces),
                candidate_triangles=int(eligible.sum()),seen_without_layer=int((eligible&seen).sum()),
                seen_with_shoe=int((eligible&visible).sum()),seen_with_shoe_if_kept_old_flags=int((old&visible).sum()),
                protected_or_outside_admissions_visible=int((~eligible&visible).sum()))


@local_build()
def mesh_type():
    return runpy.run_path(str(F01.parent/'E01/src/hair_check.py'))['_geom']().Mesh


def check(legs,gear,patches,projections=True):
    Mesh = mesh_type()
    lib = compile_probe() if projections else None
    out = {'static':True, 'unit':'BU', 'ok':True}
    with np.load(W/'shoes.npz') as before:
        for side,(v,f,d) in legs.items():
            bit = 16 if side=='L' else 32
            side_items = {k:a for k,a in gear.items() if f'Court.{side} | ' in k}
            assert len(side_items)==8
            last = next(k for k in side_items if ' | Last ' in k)
            ankle = next(k for k in side_items if ' | Ankle ' in k)
            shoes = [k for k in side_items if k!=ankle]
            baseline = all(same_surface(before[k+'__v'],before[k+'__f'],*side_items[k])
                           for k in shoes)
            meshes = {k:Mesh(*a) for k,a in side_items.items()}
            leg = Mesh(v,f)
            sock = meshes[ankle]
            sock0 = Mesh(before[ankle+'__v'],before[ankle+'__f'])
            foot = {k:leg.check(m) for k,m in meshes.items()}
            seams = {k:sock.check(meshes[k]) for k in shoes}
            # Shoe-to-shoe seams may be integral to the original design. Only
            # classify them as inherited after checking both E02 arrays exactly.
            pairs = {}
            for k,l in itertools.combinations(shoes,2):
                hit = meshes[k].check(meshes[l],overlap_only=True)
                if hit['contacts']:
                    pairs[k+' / '+l] = hit
            cuff_v,cuff_f = side_items[ankle]
            top = cuff_v[cuff_f,2].max(1) >= float(cuff_v[:,2].max())-.004
            low = cuff_v[cuff_f,2].min(1) <= float(cuff_v[:,2].min())+.004
            cuff = {k:leg.check(Mesh(cuff_v,cuff_f[test])) for k,test in [('upper',top),('lower',low)]}
            cuff['extremes_z_BU'] = [float(cuff_v[:,2].min()),float(cuff_v[:,2].max())]
            sleeve_self = sock.check(sock,ignore_shared=True,overlap_only=True)
            local_self = leg.check(leg,ignore_shared=True,overlap_only=True)
            ranges = footprint(v,f,d['parent'])
            masks = patches[side]
            active = np.repeat((masks[2][:,0]&bit)!=0,2)
            old = np.repeat((masks[1][:,0]&bit)!=0,2)
            summary = out[side] = dict(
                toe_to_calf_self=local_self,sock_self=sleeve_self,skin_to_items=foot,
                sock_to_shoe=seams,skin_to_sock_cuffs=cuff,
                E02_sock_to_last=sock0.check(meshes[last]),shoe_parts_exact_E02=baseline,
                shoe_pair_tests=21,shoe_join_contacts=pairs,minimum_skin_to_last_BU=foot[last]['distance_BU'],
                minimum_skin_to_sock_BU=foot[ankle]['distance_BU'],
                minimum_sock_to_shoe_BU=min(x['distance_BU'] for x in seams.values()),
                outsole_min_z_BU=float(side_items[last][0][:,2].min()),support=ranges)
            if projections:
                vis = visibility(lib,v,f,side_items[last],active,old)
                summary['visibility'] = vis
                out['ok'] &= vis['seen_with_shoe']==0
            out['ok'] &= (baseline and all(x['contacts']==0 for x in [*foot.values(),*seams.values(),sleeve_self,local_self])
                and abs(summary['outsole_min_z_BU'])<1e-7 and abs(float(v[:,2].min())-.018)<1e-7
                and ranges['regions']['heel']['within_1e-5_BU']>0 and ranges['regions']['forefoot']['within_1e-5_BU']>0)
            print('FOOTWEAR',side,'insole, sock, sleeve/last',summary['minimum_skin_to_last_BU'],
                  summary['minimum_skin_to_sock_BU'],summary['minimum_sock_to_shoe_BU'],
                  'inherited joins',len(pairs), 'visibility',summary.get('visibility'),flush=True)
    return out


def candidate(label='reopen', projections=False, *, r2=False):
    """Low-memory preview ONLY. Not certified as final Blender data."""
    if Path(label).name != label:
        raise ValueError('Use a local candidate name')
    samples = R2/'work' if r2 else W
    api = runpy.run_path(str(HERE/'footwear.py'))
    gear,legs = {},{}
    with np.load(W/'shoes.npz') as a:
        for k in a.files:
            if not k.endswith('__v'):continue
            p = a[k]
            if label!='E02' and ' | Ankle ' in k:
                p = api['SOCK'](p,1 if '.L |' in k else -1)
            gear[k[:-3]] = (p,a[k[:-3]+'__f'])
    for s in 'LR':
        d = api['data_for'](s)
        if label=='E02':
            v = d['v']
        else:
            with np.load(samples/f'{label}{s}.npz') as test:
                v = test['v']
                if 'f' in test:
                    d['f'] = test['f']
        legs[s] = (v,d['f'],d)
    patches,diagnostic = api['plan'](legs,gear)
    result = dict(kind='local preview, resock AFTER subdivision',stage=label,coverage=diagnostic,
                  measurements=check(legs,gear,patches,projections))
    stage = ('r2-' if r2 else 'r1-')+label
    result['sample_folder'] = str(samples.relative_to(F01))
    api['save'](f'preview-{stage}.json', result)
    return result


if __name__=='__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('label', nargs='?', default='reopen')
    parser.add_argument('--r2', action='store_true')
    parser.add_argument('--views', action='store_true')
    args = parser.parse_args()
    candidate(args.label, args.views, r2=args.r2)
