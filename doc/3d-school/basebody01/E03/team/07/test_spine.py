"""Numerical joint/mesh trial for E03. Requires only local extracts, NumPy and SciPy.
Run as a script. No Blender, no access to .blend.  All output is written here.
The DQ reference is a unit dual-quaternion skin of pivoted FK transforms.
"""
from pathlib import Path
import hashlib, json, time
import numpy as np
from scipy.spatial.transform import Rotation
import spine

P = Path(__file__).resolve().parent
B = P.parents[2]
W = P.parents[1]/'work'
records = json.loads((B/'E02-neck/records/joints.json').read_text())
axes = np.array([records['joints'][n]['xyz'] for n in spine.N01])
rig = {b['name']:b for b in json.loads((P.parent/'02/bones.json').read_text())}
assert np.allclose(axes, np.array([rig[n]['head'] for n in spine.BONES]), atol=1e-12, rtol=0)
NARROW = tuple((pt[2]-.022, pt[2]+.022) for pt in axes[1:])
METHODS = {'A': (NARROW, 'DQ'), 'B': (spine.INTERVALS, 'LBS'), 'C': (spine.INTERVALS, 'DQ')}
TESTS = {
    'rest':(0,0,0,0), 'pitch10':(10,0,0,0), 'pitch20':(20,0,0,0), 'pitch30':(30,0,0,0),
    'back12':(-12,0,0,0), 'sideL10':(0,10,0,0),'sideL20':(0,20,0,0),
    'sideR10':(0,-10,0,0),'sideR20':(0,-20,0,0),
    'turnL15':(0,0,15,0), 'turnL30':(0,0,30,0), 'turnR15':(0,0,-15,0), 'turnR30':(0,0,-30,0),
    'counter':(0,0,24,-8), 'combo':(15,8,22,0)
}
SAMPLES = (0.,.25,.5,.75,1.,0.)

def save(path, data):
    (P/path).write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False,
        default=lambda x: x.tolist() if isinstance(x,np.ndarray) else x.item())+'\n')


def load(tag):
    data = np.load(W/(tag+'.npz'))
    v, f = data['v'].astype(float), data['f']
    if tag == 'spine':
        valid = np.isin(data['E02 Region'], [2,3,4])
    else:
        t = v[f]
        # Garment sample for the torso experiment only. Exclude neck, sleeves, thighs.
        valid = (np.abs(t[:,:,1]).max(1)<.098)&(t[:,:,2].min(1)>.635)&(t[:,:,2].max(1)<.803)
    vi, ff = np.unique(f[valid].ravel(),return_inverse=True)
    return {'v':v[vi],'f':ff.reshape(-1,3), 'ids':data['ids'][vi],
            'faces':data['faces'][valid], 'polys':data['polys'][valid]}


def w_for(v,method):
    return np.column_stack(list((spine._partition(v[:,2], NARROW) if method=='A'
            else spine.weights(v)).values()))


def qmul(a,b):
    return np.column_stack((a[:,:3]*b[:,3,None]+b[:,:3]*a[:,3,None]+np.cross(a[:,:3],b[:,:3]),
                            a[:,3]*b[:,3]-np.sum(a[:,:3]*b[:,:3],1)))


def dot(a,b):
    return np.einsum('ij,ij->i',a,b)


def norm(a):
    return np.sqrt(dot(a,a))


def fk(angles):
    pitch,side,turn,pelvis = angles
    rv = np.array(list(spine.rotations(pitch,side,turn).values()))
    rv[0,2] = pelvis
    mats, shifts = [], []
    R,t = np.eye(3),np.zeros(3)
    for pivot,delta in zip(axes,Rotation.from_rotvec(rv,degrees=True).as_matrix()):
        old = R
        R = R@delta
        t = t + (old-R)@pivot
        mats.append(R)
        shifts.append(t)
    m,s = np.array(mats), np.array(shifts)
    q = Rotation.from_matrix(m).as_quat()
    assert np.min(q@q.T)>0
    d = qmul(np.column_stack((s,np.zeros(len(s)))),q)*.5
    # Verify coincidence of the joined end and next pivot after FK.
    end = np.einsum('ijk,ik->ij',m[:-1],axes[1:])+s[:-1]
    head = np.einsum('ijk,ik->ij',m[1:],axes[1:])+s[1:]
    assert np.max(norm(end-head)) < 1.e-12
    return m,s,q,d


def blend(w,pose,method):
    m,s,q,d = pose
    if METHODS[method][1]=='LBS':
        return (w@m.reshape(5,9)).reshape(-1,3,3), w@s
    r = w@q
    length = np.linalg.norm(r,axis=1)[:,None]
    r /= length
    # Orthogonalization of d only changes the scalar part of d * conj(r).
    trans = 2*qmul(w@d/length, r*[-1,-1,-1,1])[:,:3]
    return Rotation.from_quat(r).as_matrix(), trans


def deform(v,w,pose,method):
    m,t = blend(w,pose,method)
    return np.einsum('ijk,ik->ij',m,v)+t, m


def edges(v,f):
    a,b,c = v[f].transpose(1,0,2)
    u,w = b-a, c-a
    n = np.cross(u,w)
    area = norm(n)
    assert area.min()>1e-14
    return dot(u,u),dot(u,w),dot(w,w),n/area[:,None],area


def adjacency(f):
    e = np.stack((f,np.roll(f,1,axis=1)),axis=2).reshape(-1,2)
    i = np.sort(e,axis=1) @ np.array([int(f.max())+1,1])
    o = np.argsort(i)
    u = i[o]
    assert not np.any(u[:-2]==u[2:])
    shared = np.flatnonzero(u[1:]==u[:-1])
    return o[shared]//3,o[shared+1]//3


def dihedral(normal,adj):
    a,b = adj
    return np.rad2deg(np.arccos(np.clip(dot(normal[a],normal[b]),-1,1)))


def measure(v,rot,mesh,ref):
    f = mesh['f']
    A,B,C,N,S,adj,phi = ref
    a,b,c,n,s = edges(v,f)
    # Eigenvalues of G_rest^{-1} G_posed, sqrt gives principal stretches.
    tr = (a*C+c*A-2*b*B)/(S*S)
    diff = np.sqrt(np.maximum(0.,tr**2-4*(s/S)**2))
    lo,hi = np.sqrt(.5*(tr-diff)),np.sqrt(.5*(tr+diff))
    n0 = np.einsum('ijk,ik->ij', rot[f].mean(1), N)
    cosine = dot(n, n0)/norm(n0)
    change = np.abs(dihedral(n,adj)-phi)
    return {'min_stretch':lo.min(), 'p01_stretch':np.quantile(lo,.01),
            'max_stretch':hi.max(), 'p99_stretch':np.quantile(hi,.99),
            'most_compressed_tri':mesh['faces'][lo.argmin()], 'most_stretched_tri':mesh['faces'][hi.argmax()],
            'min_twice_area_BU2':s.min(), 'area_ratio':s.sum()/S.sum(),
            'nonpositive_local_normal':np.count_nonzero(cosine<=0),
            'max_local_drift_deg':np.rad2deg(np.arccos(np.clip(cosine.min(),-1,1))),
            'dihedral_change_max_deg':change.max(),'dihedral_change_p99_deg':np.quantile(change,.99)}


def section_edges(mesh,z):
    v,f = mesh['v'], mesh['f']
    a = v[f][:,:,2]
    ff = f[(a.min(1)<=z)&(a.max(1)>z)]
    gg = np.roll(ff,-1,axis=1)
    t = (v[ff,2]<=z)!=(v[gg,2]<=z)
    x,y = ff[t],gg[t]
    assert len(x)==2*len(ff)
    assert np.all(np.unique(np.minimum(x,y)*np.int64(len(v))+np.maximum(x,y),return_counts=True)[1]==2)
    alpha = ((z-v[x,2])/(v[y,2]-v[x,2]))[:,None]
    return x,y,alpha


def section(v,cut):
    x,y,a=cut
    return v[x]+(v[y]-v[x])*a


def dimensions(q):
    # Cross-section is star shaped. Pair ordering follows triangles, not a
    # stitched new loop. Summing absolute central wedges gives exact slice area.
    flat = q[:,:2]-q[:,:2].mean(0)
    (a,b),(c,d)=flat[0::2].T,flat[1::2].T
    return np.array([np.ptp(q[:,0]),np.ptp(q[:,1]),.5*np.abs(a*d-b*c).sum(),
                     norm(q[0::2]-q[1::2]).sum()])


def section_report(v,pose,method,cuts):
    z = np.array(list(cuts))
    axis = np.column_stack((np.interp(z,axes[:,2],axes[:,0]),np.zeros_like(z),z))
    w = w_for(axis,method)
    m,t = blend(w,pose,method)
    # Rigid frame only, no inverse LBS shrink compensation.
    orient = blend(w,pose,'C')[0]
    origin = np.einsum('ijk,ik->ij',m,axis)+t
    stats = []
    for i,(cut,base) in enumerate(cuts.values()):
        q = (section(v,cut)-origin[i])@orient[i]
        stats.append(np.r_[dimensions(q)/base,np.abs(q[:,2]).max()])
    ar = np.array(stats)
    return {'section_min_area_ratio':ar[:,2].min(), 'section_max_area_ratio':ar[:,2].max(),
            'max_plane_drift_BU':ar[:,4].max(), 'waist_ratios_D_W_A_C':ar[np.argmin(abs(z-.75)),:4],
            'max_section_size_change':np.max(abs(ar[:,:2]-1.))}


def enclosed_slab(v,f):
    """For measurement only, close the same two torso boundary rings each time."""
    inside=(v[:,2]>=.625)&(v[:,2]<=.815)
    cut=f[inside[f].all(1)]
    directed=np.stack((cut,np.roll(cut,-1,axis=1)),axis=2).reshape(-1,2)
    _,indices,count=np.unique(np.sort(directed,axis=1),axis=0,return_index=True,return_counts=True)
    boundary=directed[indices[count==1]]
    lower=v[boundary[:,0],2]<.7
    rings=(boundary[lower],boundary[~lower])
    facets=[cut]
    for i,r in enumerate(rings):
        assert len(r)==len(np.unique(r[:,0]))==128
        assert np.array_equal(np.sort(r[:,0]),np.sort(r[:,1]))
        facets.append(np.column_stack((r[:,1],r[:,0],np.full(len(r),len(v)+i))))
    fc=np.vstack(facets)
    edges=np.stack((fc,np.roll(fc,-1,axis=1)),axis=2).reshape(-1,2)
    a=edges[:,0]*(len(v)+2)+edges[:,1]
    b=edges[:,1]*(len(v)+2)+edges[:,0]
    assert len(np.unique(a))==len(edges) and np.array_equal(np.sort(a),np.sort(b))
    assert len(np.unique(fc))-len(edges)//2+len(fc)==2
    bounds=[[float(v[r,2].min()),float(v[r,2].max())] for r in rings]
    def signed(q):
        centers=np.array([q[r[:,0]].mean(0) for r in rings])
        pts=np.vstack((q,centers))-centers.mean(0)
        a,b,c=pts[fc].transpose(1,0,2)
        return dot(a,np.cross(b,c)).sum()/6.
    initial=signed(v)
    assert initial>0
    return signed,dict(rest_BU3=initial,boundary_rest_Z_BU=bounds,
                       source_triangles=len(cut),artificial_cap_triangles=len(fc)-len(cut))


def run():
    mesh = load('spine')
    v,f = mesh['v'],mesh['f']
    base = edges(v,f)
    adj = adjacency(f)
    ref = (*base,adj,dihedral(base[3],adj))
    cuts = {}
    for z in np.arange(625,816,5)*.001:
        cut = section_edges(mesh,z)
        cuts[z] = (cut,dimensions(section(v,cut)))
    assert np.allclose(cuts[.75][1][:2],[.082419548159,.124576190785],atol=1e-8,rtol=0.)
    volume,slab=enclosed_slab(v,f)
    study = {'slab':slab,'source':{'extract':'../../work/spine.npz','sha256':hashlib.sha256((W/'spine.npz').read_bytes()).hexdigest(),
                     'regions':[2,3,4],'vertices':len(v),'triangles':len(f),
                     'waist_D_W_A_C':cuts[.75][1], 'z_sections_BU':list(cuts)},
           'methods':METHODS, 'bones':spine.BONES,'heads_BU':axes,'shares':spine.SHARES,
           'angle_order':['pitch','side','turn','pelvis_turn'], 'samples':SAMPLES, 'tests':TESTS,
           'cases':{}}
    saved = dict(ids=mesh['ids'],faces=mesh['faces'],polys=mesh['polys'],tri=f,bones=np.array(spine.BONES))
    for method in METHODS:
        w = w_for(v,method)
        saved['weights_'+method] = w
        delta = np.abs(w[f]-w[np.roll(f,1,axis=1)])
        result = {'max_weight_error':np.max(np.abs(w.sum(1)-1.)), 'min_weight':w.min(),
                  'max_bones':np.count_nonzero(w>0,axis=1).max(),'max_edge_jump':delta.max(), 'runs':{}}
        assert w.min()>=0. and result['max_weight_error']<1.e-12
        study['cases'][method]=result
        start = time.monotonic()
        for name,angles in TESTS.items():
            samples = result['runs'][name] = []
            for i,alpha in enumerate(SAMPLES):
                pose = fk(np.array(angles)*alpha)
                v1,rot = deform(v,w,pose,method)
                met = measure(v1,rot,mesh,ref)
                met['slab_volume_ratio']=volume(v1)/slab['rest_BU3']
                met.update(section_report(v1,pose,method,cuts))
                if alpha==0:
                    err=norm(v1-v)
                    met.update(rest_err_max_BU=err.max(),rest_err_p99_BU=np.quantile(err,.99),rest_err_mean_BU=err.mean())
                    assert np.max(err)<1e-11
                samples.append(met)
        result['elapsed_seconds'] = time.monotonic()-start
        print(method, result['elapsed_seconds'], 's', result['max_weight_error'], result['max_edge_jump'],flush=True)
        for name in ('pitch30','sideL20','turnL30','combo'):
            q=result['runs'][name][-2]
            print(name,*(round(q[k],7) for k in
                ['min_stretch','max_stretch','max_local_drift_deg','dihedral_change_max_deg',
                 'section_min_area_ratio','section_max_area_ratio','max_plane_drift_BU']),flush=True)
    save('metrics.json',study)
    np.savez_compressed(P/'comparison.npz',**saved)


if __name__=='__main__':
    run()
