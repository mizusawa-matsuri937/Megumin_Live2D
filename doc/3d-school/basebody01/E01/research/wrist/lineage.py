"""Reconcile section geometry, exact envelope data, and the independent assembly."""
from pathlib import Path
import hashlib, json, sys
import numpy as np
OUT=Path(__file__).resolve().parent
E=OUT.parents[1]
sys.path.insert(0,str(E/'src'))
import cuff
from hand import deform


def fingerprint(a):
    return hashlib.sha256(np.ascontiguousarray(a).tobytes()).hexdigest()


def legacy(h,body,source,engine):
    vertices=source['V'];faces=source['F'];material=source['I']
    bv=body['body_v'];bf=body['body_f']
    r=dict(method='A03 original, triangles touching axial crop -0.053 < d < 0.080, radial < 0.072 BU',
           body_sha256=fingerprint(bv),body_faces_sha256=fingerprint(bf))
    for side in 'LR':
        o,axes=cuff.frame(h,side)
        loc=(vertices-o)@axes
        keep=(np.linalg.norm(loc[:,:2],axis=1)<.072)&(loc[:,2]>-.08)&(loc[:,2]<.053)
        vv,ff,selected=cuff.subset(vertices,faces,keep)
        mm=material[selected]
        pairs=engine.intersections(bv,bf,vv,ff)
        assert (pairs[:,5]>0).all()
        p=vv[ff[pairs[:,1].astype(int)]].astype('f8')
        q=bv[bf[pairs[:,0].astype(int)]].astype('f8')
        seam=cuff.seam_test(q,p,o,axes)
        mi,count=np.unique(mm[pairs[:,1].astype(int)],return_counts=True)
        assert np.array_equal(mi,[4])
        r[side]=dict(sleeve_triangles=len(ff),
                     intersections_by_source_mat={str(k):int(n) for k,n in zip(mi,count)},
                     blind_end=seam)
    cuff.save_json('legacy.json',r)
    return r


def reconcile(h):
    audit=json.loads((E/'records/hand.json').read_text())
    seam=json.loads((OUT/'seam.json').read_text())
    poses=json.loads((OUT/'poses.json').read_text())
    H=h['H'];G=h['G'];HF=h['HF'];GF=h['GF']
    # Derive the weld a different way, by a numerical lexicographic XYZ sort.
    order=np.lexsort((H[:,2],H[:,1],H[:,0]))
    distinct=np.r_[True,np.any(H[order[1:]]!=H[order[:-1]],axis=1)]
    retained=order[distinct]
    kept=np.sort(retained)
    reverse=np.empty(len(H),dtype='i4')
    reverse[order]=np.searchsorted(kept,retained)[np.cumsum(distinct)-1]
    assert np.array_equal(H[kept][reverse],H)
    assert len(H)-len(kept)==audit['weld_identical']
    r=dict(original_hand_vertices=len(H),welded_vertices=len(kept),welded_duplicates=len(H)-len(kept))
    for side in 'LR':
        signs=[np.linalg.det(h[k].astype('f8')[:3,:3]) for k in (side,side+'G')]
        assert signs[0]*signs[1]>0
        idx=[0,2,1] if signs[0]<0 else [0,1,2]
        hv=cuff.baked(h,side,'H')
        assert fingerprint(hv)==seam[side]['hand_sha256']
        counterpart=audit['inputs'][side]
        hashes=dict(H=fingerprint(hv[kept]),HF=fingerprint(reverse[HF[:,idx]]),
                    G=fingerprint(cuff.baked(h,side,'G')),GF=fingerprint(GF[:,idx]))
        assert all(counterpart[k]==x for k,x in hashes.items())
        r[side]=dict(geometry_hashes=hashes,assembly_match=True,
                     maximum_welded_coordinate_error_BU=float(np.max(np.abs(hv[kept][reverse]-hv))),
                     source_dets=signs,winding=idx)
    for pose in ['open','half','rod']:
        hh,gg,meta=deform(H,G,pose)
        q=cuff.baked(h,'L','H',hh)
        w=cuff.baked(h,'L','G',gg)
        target=audit['inputs']['L'] if pose=='open' else audit['poses'][pose]
        assert np.array_equal(q[kept][reverse],q)
        assert fingerprint(q[kept])==target['H'] and fingerprint(w)==target['G']
        assert fingerprint(q)==poses[pose]['hand_world_sha256']
        assert fingerprint(w)==poses[pose]['glove_world_sha256']
        assert np.array_equal(hh[H[:,2]>=.535],H[H[:,2]>=.535])
        assert np.array_equal(gg[G[:,2]>=.535],G[G[:,2]>=.535])
        r[pose]=dict(assembly_match=True,envelope_match=True,maximum_welded_coordinate_error_BU=0,
                     stationary_above_local_z=.535)
    r['UV']='UVs not re-exported in work/hand.npz; the primary assembly asserts exact face-corner UV equality.'
    cuff.save_json('lineage.json',r)
    return r


if __name__=='__main__':
    h=np.load(E/'work/hand.npz')
    body=np.load(E/'work/support_K.npz')
    s=np.load(E/'work/shell.npz')
    r=legacy(h,body,s,cuff.Distance())
    print('Legacy',r['L']['intersections_by_source_mat'],r['R']['intersections_by_source_mat'])
    q=reconcile(h)
    print('Reconciled',q['welded_duplicates'],q['open'],q['half'],q['rod'])
