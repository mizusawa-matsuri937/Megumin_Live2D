"""Audit changed long side lock triangles and contacts using the exported D02 world mesh."""
from run import *
import hashlib

LOCKS=ROOT.parent/'locks'/'patch.npz'

def audit_locks(path=LOCKS):
    p=np.load(path);d=np.load(WORK/'head.npz')
    v,f,ids,fi=d['v'],d['f'],d['ids'],d['fi']
    hair=np.load(WORK/'head_hair.npy')>.5
    w=substitute(v,ids,path)
    moved=np.any(v!=w,axis=1);touched=moved[f].any(axis=1)
    assert np.array_equal(ids[moved],p['ids'])
    assert np.array_equal(fi[touched],p['fi'])
    delta=w[moved].astype('f8')-v[moved]
    labels=p['labels']
    n0,n1=[np.cross(o[:,1]-o[:,0],o[:,2]-o[:,0])
           for o in [v[f[touched]].astype('f8'),w[f[touched]].astype('f8')]]
    a,b=np.linalg.norm(n0,axis=1),np.linalg.norm(n1,axis=1)
    sel=(a>0)&(b>0)
    corr=np.sum(n0[sel]*n1[sel],axis=1)/(a[sel]*b[sel])
    untouched=f[~touched]
    touched_f=f[touched]
    # In both D02 and A02, changed faces are strictly below this Z slab.
    # Keep any static triangle crossing the slab for a conservative self-test.
    top=float(max(v[touched_f,2].max(),w[touched_f,2].max()))
    assert top<.66
    active=(v[untouched,2]<=top+.001).any(1)
    unchanged_near=untouched[active]
    near_fi=fi[~touched][active];move_fi=fi[touched]
    unchanged=Mesh(*compact(v,unchanged_near))
    record=dict(moved_vertices=int(moved.sum()),affected_triangles=int(touched.sum()),
                moved_right_left=[int((labels==i).sum()) for i in (-1,1)],
                nonhair_triangles=int(np.count_nonzero(touched&~hair)),
                z_highest_touched_D02=top,stationary_face_count=int(len(near_fi)),
                zero_area_before_after=[int((a==0).sum()),int((b==0).sum())],
                original_zero_repaired=int(((a==0)&(b>0)).sum()),introduced_zero=int(((a>0)&(b==0)).sum()),
                normals_rotated_90_or_more=int(np.count_nonzero(corr<=0)),min_cos=float(np.min(corr)),
                area_ratio_percentiles_0_05_50_95_100=np.percentile(b[sel]/a[sel],[0,5,50,95,100]).tolist(),
                delta_min_max=[delta.min(0).tolist(),delta.max(0).tolist()])
    for label,vs in [('before',v),('after',w)]:
        changed=Mesh(*compact(vs,touched_f));record[label]={}
        for key,m,refs in [('self_nonadjacent',changed,move_fi),('other_head_nonadjacent',unchanged,near_fi)]:
            r,pairs=changed.check(m,ignore_shared=True,overlap_only=True,contact_cap=2048)
            assert len(pairs)==r['contacts']
            r['original_face_pairs']=sorted([sorted([int(move_fi[int(a)]),int(refs[int(b)])]) for a,b in pairs[:,:2]])
            record[label][key]=r
    def all_hits(label):
        return set(tuple(x) for r in record[label].values() for x in r['original_face_pairs'])
    record['new_nonadjacent_face_pairs']=sorted(all_hits('after')-all_hits('before'))
    record['removed_nonadjacent_face_pairs']=sorted(all_hits('before')-all_hits('after'))
    # Compare coincident D02 seam copies before and after deformation, in exact float32 coordinates.
    match=(v[:,2]<top+.001)
    old,new=[np.ascontiguousarray(q[match]).view('V12').reshape(-1) for q in (v,w)]
    order=np.argsort(old)
    record['split_seams']=int(np.count_nonzero((old[order[1:]]==old[order[:-1]])&(new[order[1:]]!=new[order[:-1]])))
    return record
if __name__=='__main__':
    print(json.dumps(audit_locks(),indent=2))
