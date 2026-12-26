"""FK parameter search for a natural, near-waist contact. No .blend access."""
from pathlib import Path
import numpy as np,sys,json
from scipy.optimize import least_squares
from scipy.spatial import cKDTree
HERE=Path(__file__).resolve().parent
P=HERE.parents[1]
sys.path.insert(0,str(P/'src'))
import poses as ps
import skin
sys.path.insert(0,str(HERE.parent/'09'))
from world import mkdq,dual

recipe=next(row for row in ps.recipes() if row['id']=='P06')
source=recipe['L'].copy()
V={k:ps.pt(k+'.L') for k in ('shoulder','elbow','wrist','palm','index.tip','middle.tip','thumb.tip')}
guide=ps.hands.N01['hands']['L']
def params(theta):
    elev,spread,elbow,swivel,twist,wrist,deviate=theta
    return dict(plane='front',elev=elev,spread=spread,elbow=elbow,swivel=swivel,twist=twist,wrist=wrist,deviate=deviate,hand='relaxed')
def arm(theta):
    return ps.fk({**reset[0],**ps.arm_pose('L',**params(theta))},reset[1])
def display(tm):
    rot=tm['hand.L'][:3,:3]
    return dict(wrist=ps.mov(tm['hand.L'],V['wrist']),palm=ps.mov(tm['palm.L'],V['palm']),
                elbow=ps.mov(tm['forearm.L'],V['elbow']),dorsal=rot@guide['dorsal'],
                thumb=ps.mov(tm['thumb.03.L'],V['thumb.tip']),middle=ps.mov(tm['middle.03.L'],V['middle.tip']))
def warp(v,kind,tm):
    posed=np.empty_like(v)
    for ids,w in ps.skin.batches(v,kind):
        tr=np.stack([tm[k] for k in w.keys()])
        posed[ids]=dual(v[ids],np.column_stack(list(w.values())),mkdq(tr))
    return posed
reset=ps.pose({**recipe,'L':ps.relaxed('L')},1.)
spinem=ps.fk(*reset)
def fabric():
    rows=[]
    for k in ('shirt','shorts'):
        v=np.load(ps.W/(k+'_eval.npz'))['v']
        sel=v[(v[:,1]>0)&(v[:,2]>.55)&(v[:,2]<.80)]
        rows.append(warp(sel,k,spinem))
    return np.vstack(rows)

def search():
    start=np.array([-18,24,74,64,0,-8,0])
    for a in range(3):
        def loss(t):
            s=display(arm(t))
            return np.r_[(s['palm']-[.063,.090,.695])*250,(s['middle']-[.102,.062,.654])*90,
                         (s['dorsal']-[.52,.82,.22])*3,
                         (s['elbow']-[-.055,.170,.755])*14,
                         (t-start)/[27,17,31,36,60,25,20]]
        r=least_squares(loss,start,bounds=([-68,12,42,5,-65,-38,-19],[6,53,112,104,65,38,19]))
        print(r.x.round(3),{k:v.round(4) for k,v in display(arm(r.x)).items()})
        start[4]=(-1 if a==1 else 1)*50
if __name__=='__main__':search()

def tactical():
    start=np.array([-18,24,74,64,0,-8,0])
    garment=fabric()
    tree=cKDTree(garment)
    with np.load(ps.W/'handL.npz') as z:pts=z['v'][::80].copy()
    def result(th):
        tm=arm(th)
        y=warp(pts,'body',tm)
        d,iv=tree.query(y)
        return y[d.argmin()],d.min(),int(sum(d<.002)),tm
    candidates=[]
    for k in range(7):
        u=1-k/6
        target=np.array([.062+.025*u,.087-.013*u,.69+.007*u])
        s0=np.array([.095+.026*u,.064-.030*u,.661+.004*u])
        for rho in (0.,.004,.008,.012):
            def loss(t):
                s=display(arm(t))
                return np.r_[(s['palm']-target-[.64*rho,.77*rho,0])*300,(s['middle']-s0-[.64*rho,.77*rho,0])*90,
                             (s['dorsal']-[.52+.25*u,.80-.22*u,.26])*2,
                             (s['elbow']-[-.035,.177,.77])*22,
                             (t-start)/[26,17,31,36,55,25,20]]
            r=least_squares(loss,start,bounds=([-54,12,42,5,-65,-38,-19],[6,53,112,104,65,38,19]))
            th=r.x.round(2);pos,dist,bad,tm=result(th)
            c=display(tm)
            print(' '.join(str(j) for j in th),round(dist,5),bad,'palm',c['palm'].round(3),'closest',pos.round(3),flush=True)
            candidates.append((th,dist))
    return candidates

T1=[-45.36,33.34,103.94,39.14,-31.85,-7.82,0.07]
T2=[-47.20,33.30,103.81,39.50,-32.28,-9.74,0.]
T3=[-50.68,33.14,103.24,38.72,-34.23,-12.79,.24]
def bvh():
    import runpy,os,tempfile
    with tempfile.TemporaryDirectory(dir=HERE,prefix='local_') as tmp:
        env=['TMP','TEMP','TMPDIR','CLANG_MODULE_CACHE_PATH']
        old={k:os.environ.get(k) for k in env};oldtemp=tempfile.tempdir
        try:
            tempfile.tempdir=tmp
            for k in env:os.environ[k]=tmp
            return runpy.run_path(str(P.parent/'E01/src/hair_check.py'))['_geom']().Mesh
        finally:
            tempfile.tempdir=oldtemp
            for k,v in old.items():
                if v is None:os.environ.pop(k,None)
                else:os.environ[k]=v

def trial(Mesh,theta,t=1.,full=False):
    q={**recipe,'L':params(theta)}
    tm=ps.fk(*ps.pose(q,t))
    def patch(name,kind):
        with np.load(ps.W/(name+'.npz')) as z:v,f=z['v'],z['f']
        v=warp(v,kind,tm)
        return Mesh(v,f), v
    sh,shirt=patch('shirt_eval','shirt')
    short,shorts=patch('shorts_eval','shorts')
    sk,shoulder=patch('shoulder','body')
    ans={'theta':list(theta),'t':t,'shoulder_self':sk.check(sk,ignore_shared=True,overlap_only=True),
         'shirt_self':sh.check(sh,ignore_shared=True,overlap_only=True),
         'shoulder_shirt':sk.check(sh)}
    tree=cKDTree(np.vstack([shirt,shorts]))
    with np.load(ps.W/'handL.npz') as z:
        pts=z['v'][::47].copy()
    v=warp(pts,'body',tm)
    d,iv=tree.query(v)
    ans['sampled_gap']=d.min();ans['sampled_pos']=v[d.argmin()].tolist()
    print('TRIAL',theta,t, 'sh.self/shirt.self/sh.shirt',*[ans[k]['contacts'] for k in ['shoulder_self','shirt_self','shoulder_shirt']],round(ans['sampled_gap'],6),flush=True)
    return ans
