"""Check a torso-only rotation with the full production regional envelopes.

The relative rotations of arms, hips, head and legs are identity here.
Their inherited deformation transforms are therefore exactly equal to the
transform of their nearest moving torso ancestor. This permits an isolated
test using only the local N01 extracts with all neighboring skin fields.
"""
import sys, tempfile, os
import hashlib
import test_spine as ts
from test_spine import np, spine, rig, P, B, W, fk, TESTS, SAMPLES, save, deform
sys.path.insert(0,str(P.parents[1]/'src'))
import skin
sys.path.insert(0,str(B/'E01'/'src'))
import hair_check as hc


def integrated(v,kind):
    out=np.zeros((len(v),5))
    hist=np.zeros(len(v),'i')
    for ids,groups in skin.batches(v,kind):
        for name,a in groups.items():
            k=name
            while k not in spine.BONES:
                k=rig[k]['parent']
            out[ids,spine.BONES.index(k)]+=a
            hist[ids]+=a>0
    assert np.max(abs(out.sum(1)-1.))<1e-6 and hist.min()>0 and out.min()>=0
    return out


def provenance():
    source = [P/'spine.py', P.parents[1]/'src'/'skin.py', P.parent/'02'/'bones.json',P.parent/'03'/'neck.py',
              P.parent/'04'/'shoulder.py', P.parent/'04'/'band.npy',P.parent/'05'/'arm.py',P.parent/'08'/'legs.py']
    return {str(k.relative_to(P.parents[1])):hashlib.sha256(k.read_bytes()).hexdigest() for k in source if k.exists()}


def solve(mesh,w):
    """Search distributed motion only, leaving the approved skin field untouched."""
    from scipy.optimize import minimize
    v,f=mesh['v'],mesh['f']
    A,Cross,C,N,S=ts.edges(v,f)
    base=spine.SHARES.copy()
    results={}
    for track,test in [('pitch','pitch30'),('side','sideL20'),('turn','turnL30')]:
        orig=np.asarray(base[track][1:])
        angles=TESTS[test]
        m,t,q,d=fk(angles)
        head=np.array([.04036,.00007,.976])
        ref=m[-1]@head+t[-1]
        def energy(x,full=False):
            if x.shape==(3,):
                x=np.r_[x,1.-x.sum()]
            bounds=np.array([[.12,.12,.14,.055],[.36,.4,.40,.27]])
            penalty=max(0.,np.max(bounds[0]-x),np.max(x-bounds[1]))
            spine.SHARES[track]=(0.,*x)
            pose=fk(angles)
            y,r=deform(v,w,pose,'C')
            dev=np.linalg.norm(pose[0][-1]@head+pose[1][-1]-ref)
            a,b,c,n,s=ts.edges(y,f)
            tr=(a*C+c*A-2*b*Cross)/(S*S)
            diff=np.sqrt(np.maximum(0.,tr**2-4*(s/S)**2))
            lo,hi=np.sqrt(.5*(tr-diff)),np.sqrt(.5*(tr+diff))
            err=np.maximum(1.-lo,hi-1.)
            regular=np.square(x-orig).sum()
            score=.65*err.max()+.20*np.mean(err**6)**(1./6)+.15*np.mean(err**2)**.5
            score+=.090*regular+2.5*max(0.,dev-.006)+4.*penalty
            if full:
                return dict(shares=x,min_stretch=lo.min(),max_stretch=hi.max(),head_shift_BU=dev,score=score)
            return score
        before=energy(orig,True)
        opt=minimize(energy,orig[:3],method='Nelder-Mead',options={'maxiter':180,'xatol':.0003,'fatol':.00005})
        p=np.round(opt.x,2)
        x=np.round(np.r_[p,1-p.sum()],2)
        results[track]=dict(before=before,after=energy(x,True),iterations=opt.nit)
        print(track,results[track],flush=True)
        spine.SHARES.update(base)
    save('tuning.json',dict(dependencies=provenance(),choices=results))


def check(Mesh,model):
    meshes={k:ts.load(k) for k in ('spine','shirt_eval','shorts_eval')}
    weights={k:integrated(m['v'],'body' if k=='spine' else k.split('_')[0]) for k,m in meshes.items()}
    mesh=meshes['spine']
    v,f=mesh['v'],mesh['f']
    base=ts.edges(v,f)
    adj=ts.adjacency(f)
    ref=(*base,adj,ts.dihedral(base[3],adj))
    volume,slab=ts.enclosed_slab(v,f)
    report=dict(model=model,dependencies=provenance(),slab=slab,
                scope='Local NumPy FK trial including the neighboring skin fields. Other relative joint transforms stay at rest. Artificial section caps are volume-only. Samples share cached triangle results at identical controls.',
                tests=TESTS,samples=SAMPLES,runs={})
    cached={}
    before=spine.SHARES.copy()
    try:
        if model=='coordinated':
            spine.SHARES.update(spine.COORDINATED_SHARES)
        report['shares']=spine.SHARES.copy()
        for name,angles in TESTS.items():
            out=[]
            for ratio in SAMPLES:
                key=tuple(np.array(angles)*ratio)
                if key not in cached:
                    pose=fk(key)
                    geom={}
                    for tag,part in meshes.items():
                        q,r=deform(part['v'],weights[tag],pose,'C')
                        geom[tag]=Mesh(q,part['f'])
                        if tag=='spine':
                            data=ts.measure(q,r,mesh,ref)
                            data['slab_volume_ratio']=volume(q)/slab['rest_BU3']
                            if ratio==0:
                                data['rest_error_max']=ts.norm(q-v).max()
                    for i,x in enumerate(meshes):
                        for y in list(meshes)[i:]:
                            result=geom[x].check(geom[y],ignore_shared=x==y,overlap_only=x==y)
                            if 'face_ids' in result:
                                result['global_tri']=[int(meshes[k]['faces'][j]) for k,j in zip((x,y),result.pop('face_ids'))]
                            data[x+'_'+y]=result
                    cached[key]=data
                out.append(cached[key])
            report['runs'][name]=out
    finally:
        spine.SHARES.update(before)
    save('integration_'+model+'.json',report)
    print(model,len(cached),'poses',
        min(r['min_stretch'] for r in cached.values()), max(r['max_stretch'] for r in cached.values()),
        max(r['dihedral_change_max_deg'] for r in cached.values()),max(r['nonpositive_local_normal']for r in cached.values()),flush=True)
    for k in next(iter(cached.values())).keys():
        if isinstance(next(iter(cached.values()))[k],dict):
            print(k,max(r[k]['contacts'] for r in cached.values()),
                  min(r[k].get('distance_BU',float('inf')) for r in cached.values()),flush=True)


if __name__=='__main__':
    mesh=ts.load('spine')
    w=integrated(mesh['v'],'body')
    solve(mesh,w)
    with tempfile.TemporaryDirectory(dir=P,prefix='kernel-') as tmp:
        tempfile.tempdir=tmp
        os.environ.update(TMPDIR=tmp,CLANG_MODULE_CACHE_PATH=tmp+'/clang')
        for mode in ['original','coordinated']:
            check(hc._geom().Mesh,mode)
