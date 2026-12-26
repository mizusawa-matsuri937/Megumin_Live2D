"""Read-only F01 foot checks with the two original E02 surface cutouts."""
import sys
import hashlib
import json
import numpy as np
from toe_refine import base, HERE, W, ROOT, BEGIN, local, unit, norms, toes, cKDTree
sys.path.insert(0,str(ROOT.parent/'E01/src'))
from hair_check import _geom

def measured(v,f):
    a,b,c=v[f].transpose(1,0,2)
    nn=np.cross(b-a,c-a)
    return unit(nn),.5*np.linalg.norm(nn,axis=1)

def pairs(f):
    edge=np.sort(np.column_stack([f.ravel(),np.roll(f,1,axis=1).ravel()]),axis=1)
    _,rev,n=np.unique(edge,axis=0,return_inverse=True,return_counts=True)
    order=np.argsort(rev)
    return (order[n[rev[order]]==2]//3).reshape(-1,2)

def sha(v):
    return hashlib.sha256(np.ascontiguousarray(v)).hexdigest()

def candidate(name,s):
    if name in ('web','web_crest'):
        with np.load(W/f'fine{s}.npz') as d:
            v=d['v']+np.load(HERE.parent/'05-topology/web.npz')[s]
            if name=='web_crest':
                v+=np.load(HERE/'crest.npz')[s]
            return v,d['nail']
    basedir=HERE if name in ('toe','soft','silk') else W
    with np.load(basedir/f'{name}{s}.npz') as d:
        pts=d['v']
        if basedir==HERE:
            fit=np.load(W/f'fit{s}.npz')['v']
            assert np.array_equal(pts,fit+d['delta'])
            assert np.isfinite(d['uvw']).all()
            assert np.all(d['uvw'][:,2]>=0) and np.all(d['uvw'][:,2]<=1)
            assert np.all(d['delta'][fit[:,0]<(.064 if name=='silk' else .06)]==0)
        return pts,d['nail']

def measure(name,s):
    idx='LR'.index(s)
    sg=1-2*idx
    g=base[idx]
    f=g['f']
    old=local(g['v'],sg)
    v,nail=candidate(name,s)
    assert np.isfinite(v).all() and np.isfinite(nail).all()
    vv=local(v,sg)
    fn,fa=measured(vv,f)
    on,oa=measured(old,f)
    fold=(fn*on).sum(1)
    p=pairs(f)
    pa=g['parent']
    angles=np.rad2deg(np.arccos(np.clip(np.sum(fn[p[:,0]]*fn[p[:,1]],1),-1,1)))
    angles=angles[vv[f[p[:,0]],0].mean(1)>67]
    report={
        'sha256_xyz':sha(v),'sha256_nail':sha(nail),
        'reversed_triangles_vs_master':int(np.count_nonzero(fold<0)),
        'min_area_BU2':float(fa.min()*1e-6),
        'min_triangle_area_ratio_to_master':float(np.min(fa/oa)),
        'min_normal_dot':float(np.min(fold)),
        'forefoot_tri_dihedral_deg':dict(over30=int(np.count_nonzero(angles>30)),p98=float(np.percentile(angles,98)),max=float(angles.max())),
        'digit':[]
    }
    # Match the frontal orthographic stage. Pad heights are measured before display offsets.
    tilt=np.deg2rad(1.25)
    n=norms(v.astype(float),f)
    for j,ids in enumerate(toes(g)):
        plate=ids[nail[ids,0]>.35]
        pts=vv[plate]
        x,y,z=pts.T
        xpx=278.5+4*y
        ypx=799.5-4*(z*np.cos(tilt)-(x-95.)*np.sin(tilt))
        distal=vv[ids]
        report['digit'].append({
            'number':j+1,
            'tip_x_BU':float(distal[:,0].max()*.001),
            'pad_z_min_from_floor_BU':float(distal[:,2].min()*.001),
            'plate_length_x_BU':float(np.ptp(x)*.001),
            'plate_min_normal_z':float(np.min(n[plate,2])),
            'plate_xyz_vertex_count':len(plate),
            'plate_front_vertex_bounds_left_right_top_bottom_px':np.round([xpx.min(),xpx.max(),ypx.min(),ypx.max()],3).tolist(),
        })
    Mesh=_geom().Mesh
    surf=Mesh(v,f)
    report['self']=surf.check(surf,ignore_shared=True,overlap_only=True)
    report['free_gap_BU']=[]
    for j in range(4):
        k0=648+92*j
        def part(k):
            ff=f[(pa>=k)&(pa<k+92)&(vv[f,0].min(1)>BEGIN[j+1]+.40)]
            return Mesh(v,ff)
        r=part(k0).check(part(k0+92))
        report['free_gap_BU'].append(r['distance_BU'])
    assert report['self']['contacts']==0 and fold.min()>0 and fa.min()>0
    print(name,s, 'angles',round(angles.max(),2),
          'gaps x1000', np.round(np.array(report['free_gap_BU'])*1000,4),
          'nail X x1000',np.round([r['plate_length_x_BU']*1000 for r in report['digit']],3),
          'nail Z normal',np.round([r['plate_min_normal_z'] for r in report['digit']],2))
    return report

def main():
    names=sys.argv[1:] or ['fit','toe','soft','silk','fine','web','web_crest']
    report={}
    L,R=[local(g['v'],1-2*j) for j,g in enumerate(base)]
    _,index=cKDTree(L).query(R)
    checked=R[:,0]>=64.
    assert len(np.unique(index[checked]))==sum(checked)
    for name in names:
        row={s:measure(name,s) for s in 'LR'}
        L,R=[local(candidate(name,s)[0],1-2*j) for j,s in enumerate('LR')]
        row['mirror_error_BU']=float(np.max(np.linalg.norm(R[checked]-L[index[checked]],axis=1))*.001)
        report[name]=row
    dest=HERE/('local-checks.json' if len(sys.argv)==1 else 'extra-checks.json')
    dest.write_text(json.dumps(report,indent=2,ensure_ascii=False,allow_nan=False)+'\n')
if __name__=='__main__':main()
