"""Evaluate only localized E03 captures supplied by the owner.
This reader never opens .blend files. Body IDs remain in the N01 global index space.
"""
import ctypes, ctypes as C, subprocess, tempfile, os, math
from world import *

def kernel():
    depth=B/'E02/research/coverage/depth.cpp'
    with tempfile.TemporaryDirectory(dir=HERE,prefix='depth-') as tmp:
        path=Path(tmp)/'probe.dylib'
        env=dict(os.environ, TMPDIR=tmp, TEMP=tmp, TMP=tmp, CLANG_MODULE_CACHE_PATH=tmp+'/modules')
        subprocess.run(['clang++','-std=c++17','-O3','-dynamiclib',str(depth),'-o',str(path)],check=True,env=env)
        lib=C.CDLL(str(path))
        p,n=C.c_void_p,C.c_int
        lib.probe.argtypes=[n,C.c_double,p,p,n,p,n,p,n,p,n,p,p]
        lib.probe.restype=None
        return lib

def visibility(lib,parts,side,res=1024):
    # Same ray directions as N01. Only the last is allowed to occlude the skin.
    v=np.ascontiguousarray(parts['Skin'].q,dtype='f8')
    f=np.ascontiguousarray(parts['Skin'].f,dtype='i4')
    shell=np.ascontiguousarray(parts['Last'].q,dtype='f8')
    outer=np.ascontiguousarray(parts['Last'].f,dtype='i4')
    bit=16 if side=='L' else 32
    with np.load(W/'feet.npz') as d:
        fi=np.searchsorted(d['faces'],parts['Skin'].faces)
        assert np.array_equal(d['faces'][fi],parts['Skin'].faces)
        cover,guard=d['E02 Cover'][fi],d['E02 Guard'][fi]
        assert not np.any(cover&guard)
        mask=(cover&bit)>0
    relevant=v[np.unique(f[mask])]
    center=(relevant.max(0)+relevant.min(0))*.5
    span=float(2.14*np.linalg.norm(relevant-center,axis=1).max())
    visible=np.zeros(len(f),'u1')
    seen=np.zeros(len(f),'u1')
    angles=[(a+5.25,b) for b in (0,25,-25,38,-38,54,-54,71,-71,80,-80,86,-86)
            for a in range(0,360,30)]+[(a,0) for a in range(0,360,15)]+[(0,90),(0,-90)]
    for a,b in angles:
        u,t=math.radians(a),math.radians(b)
        c,s,h,g=math.cos(u),math.sin(u),math.cos(t),math.sin(t)
        m=np.array([center,[-s,c,0],[-g*c,-g*s,h],[h*c,h*s,g]],'f8')
        lib.probe(res,span,m.ctypes.data,v.ctypes.data,len(v),f.ctypes.data,len(f),
                  shell.ctypes.data,len(shell),outer.ctypes.data,len(outer),
                  seen.ctypes.data,visible.ctypes.data)
    ids=parts['Skin'].faces[mask & (visible!=0)]
    return dict(resolution=res,angles=len(angles),bit=bit,marked=int(mask.sum()),
        visible_without_shoe=int((mask&seen.astype(bool)).sum()),visible_with_shoe=len(ids),
        exposed_global_triangles=ids[:150],guard_and_cover=0)

def load_sample(p,path,side):
    z=read('feet')
    with np.load(path) as d:
        frame=int(d['frame'])
        assert np.array_equal(d['ids'],z.ids)
        assert np.array_equal(d['faces'],z.faces)
        ids=np.searchsorted(z.ids,p['Skin'].ids)
        faces=np.searchsorted(z.faces,p['Skin'].faces)
        p['Skin'].q=d['feet'][ids].astype(float)
        f=d['f'][faces]
        local=np.searchsorted(ids,f)
        assert np.array_equal(ids[local],f)
        p['Skin'].f=local
        for i,key in enumerate(LABELS):
            obj='shoe'+side+str(i)
            p[key].q=d[obj].astype(float)
            p[key].f=d[obj+'_f'].astype('i')
            assert len(p[key].q)==len(p[key].v)
        for k,t in p.items():
            assert np.isfinite(t.q).all() and t.f.min()>=0 and t.f.max()<len(t.q)
    return str(frame)

def analyse_samples(paths,mesh,lib,mode='reopen'):
    states=P/'records/states.json'
    frames=json.loads(states.read_text())
    out=dict(mode=mode,states_sha256=sha256(states.read_bytes()).hexdigest(),
             resolution=1024, source_model=json.loads((P/'records/model.json').read_text()))
    for side in 'LR':
        p=items(side);bind(p)
        group=out[side]={}
        for path in paths:
            frame=load_sample(p,path,side)
            state=frames[frame]
            tt=fk(state)
            result=group[path.stem]=dict(frame=frame,id=state['id'],step=state['step'],
                npz_sha256=sha256(path.read_bytes()).hexdigest(),parts={})
            for k,d in p.items():
                err=np.linalg.norm(coordinates(d,side,tt)-d.q,axis=1)
                result['parts'][k]=dict(points=len(d.q),faces=len(d.f),xyz_sha256=sig(d.q.astype('f')),
                    triangles_sha256=sig(d.f),replica_error_mean_p99_max_BU=[err.mean(),np.quantile(err,.99),err.max()])
            result['pairs']=pair_tests(p,mesh)
            result['bare']=report(p['Skin'],'bare')
            result['shod']=report(p['Last'],'shod')
            if lib is not None:
                result['mask_visibility']=visibility(lib,p,side)
            print(path.stem,frame,side,'collisions',list(result['pairs']['contacts'].keys()),
                  'z_min_relative',result['bare']['min_z_rel_BU'],result['shod']['min_z_rel_BU'],
                  'mask',result.get('mask_visibility',{}).get('visible_with_shoe'),
                  'max_error',[round(result['parts'][k]['replica_error_mean_p99_max_BU'][-1],8) for k in ('Skin','Last')],flush=True)
            dump(mode+'.json',out)
    return out
if __name__=='__main__':
    if '--probe' in sys.argv:
        p=items('L');bind(p)
        pose(p,[-16,12,4])
        print(visibility(kernel(),p,'L'))
    else:
        paths=sorted((HERE/'samples').glob('*.npz'))
        if not paths:raise SystemExit('No local captures available')
        analyse_samples(paths,bvh(),None if '--fast' in sys.argv else kernel(),
            'reopen_fast' if '--fast' in sys.argv else 'reopen')
