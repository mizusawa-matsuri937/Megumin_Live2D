"""C26B independent support, topology, contact and intersection checks for both boots."""
from baseline import *
def plain(v,f):
    a,b,c=v[f.T].astype(float)
    return np.cross(b-a,c-a)
def contact(v,f):
    n=plain(v,f)
    floor=(v[f,2]==0).all(1)
    active=np.flatnonzero(floor)
    flat=v[f[active]].astype(float)
    c=flat.mean(1)
    report={}
    for side,sign in [('right',-1),('left',1)]:
        low=v[(v[:,2]<.025)&(v[:,1]*sign>0)]
        levels={}
        for k,sel in [('posterior_x_negative',low[:,0]<0.),('forefoot_x_gt_046',low[:,0]>.046),('middle_x_038_to_043',(low[:,0]>=.038)&(low[:,0]<=.043)),('entire',np.ones(len(low),bool))]:
            z=low[sel,2]
            levels[k]=dict(minimum_BU=float(z.min()),below_0_0005=int((z<.0005).sum()),below_0_001=int((z<.001).sum()),vertices_on_ground=int((z==0).sum()))
        for label,sel in [('heel',c[:,0]<.038),('forefoot',c[:,0]>.043),('middle',(c[:,0]>=.038)&(c[:,0]<=.043))]:
            use=(c[:,1]*sign>0)&sel
            if not np.any(use):levels[label]=dict(faces=0,area_BU2=0.);continue
            pts=flat[use].reshape(-1,3)
            vv,ff=np.unique(pts,axis=0,return_inverse=True)
            ff=ff.reshape(-1,3).astype('u4')
            stats,_=cg.adjacency(ff)
            levels[label]=dict(faces=int(use.sum()),area_BU2=float(np.abs(n[active[use],2]).sum()/2),
                upwards=int((n[active[use],2]>=0).sum()),geometric_components=int(stats['components']),
                min_xyz=pts.min(0).tolist(),max_xyz=pts.max(0).tolist())
        report[side]=levels
    return report
def comparison(p,q,f):
    a,b=plain(p,f),plain(q,f)
    va=np.linalg.norm(a,axis=1);vb=np.linalg.norm(b,axis=1)
    index=(va>0)&(vb>0)
    dots=np.einsum('ij,ij->i',a[index],b[index])/(va[index]*vb[index])
    angles=np.degrees(np.arccos(np.clip(dots,-1.,1.)))
    return dict(active_faces=len(f),zero_before=int((va==0).sum()),zero_after=int((vb==0).sum()),
        area_scale_range=[float((vb[index]/va[index]).min()),float((vb[index]/va[index]).max())],
        normal_change_p50_p95_p99_max_deg=np.quantile(angles,[.5,.95,.99,1.]).tolist(),
        normal_change_at_least_90=int((dots<=0).sum()))
def audit_shell(obj,indices,e,local):
    basis=obj.p
    height=float(basis[obj.f[indices],2].max())
    high=height+.002
    # Retain every triangle with at least one point at or below the padded upper level.
    # A triangle removed here is strictly higher than every changed triangle.
    low=basis[:,2]<=high
    u,v,w=obj.f.T
    crop=low[u]|low[v]|low[w]
    assert crop[indices].all()
    mesh=obj.subset(crop)
    result=adaptive.checked_shell(e,exact,mesh,shell_check)
    print('local' if local else 'world','candidate region',len(mesh.f),'zero',result['zero_area'],
          'self',result['self']['abnormal_pairs'],'duplicate',result['duplicate_faces'],flush=True)
    return dict(affected_faces_max_z=height,omitted_faces_strictly_above=high,mesh=result)
def run(path):
    key=sha(path)
    with np.load(path,allow_pickle=False) as a:
        ids=a['ids'];new=a['co'];keys=a.files
    old,f,t=get_host()
    assert np.issubdtype(ids.dtype,np.integer) and ids.ndim==1 and 0<=ids.min()<=ids.max()<len(old)
    assert new.dtype==old.dtype==np.float32 and new.shape==(len(ids),3) and np.isfinite(new).all()
    assert len(np.unique(ids))==len(ids)
    v=old.copy();v[ids]=new
    affected=np.zeros(len(v),bool);affected[ids]=True
    u,k,j=f.T
    changed=np.flatnonzero(affected[u]|affected[k]|affected[j])
    refzero=read(C26/'qa/host.json')['zero_area']['0']
    zero=zero_faces(v,f);assert zero==refzero
    p=old+t;q=v+t
    assert zero_faces(q,f)==refzero
    before=np.where((p[:,2]<.025))[0]
    assert np.array_equal(before,np.where(q[:,2]<.025)[0])
    marker=p[:,2]<.025
    near=f[marker[u]|marker[k]|marker[j]]
    marked=np.unique(near)
    # Exact XYZ groups must be unchanged in both directions at all coincident UV seams.
    for coords0,coords1 in ((old,v),(p,q)):
        vx0,inv0=np.unique(coords0[marked],axis=0,return_inverse=True)
        vx1,inv1=np.unique(coords1[marked],axis=0,return_inverse=True)
        assert len(vx0)==len(vx1)
        yy=np.column_stack((inv0.ravel(),inv1.ravel()))
        assert len(np.unique(yy,axis=0))==len(vx0)
    dz=(v[ids,2]-old[ids,2]).astype(float)
    zones={str(k):int(n) for k,n in zip(*np.unique(ar('mat')[changed],return_counts=True))}
    info=dict(source=BASEHASH,patch=key,patch_fields=keys,ids_count=len(ids),nonzero_changes=int(np.count_nonzero(dz)),
       first_changed_face_id=int(changed.min()),last_changed_face_id=int(changed.max()),changed_face_count=len(changed),
       max_abs_xy=float(np.abs(v[:,:2]-old[:,:2]).max()),z_delta_min_max_BU=[float(dz.min()),float(dz.max())],
       z_affected_vertices_old_high=float(old[ids,2].max()),z_affected_vertices_new_high=float(v[ids,2].max()),
       changed_material_indices=zones,coincident_point_groups_match=True,identical_triangle_order=digest(f)==hostref['triangles'],
       unchanged_zero_face_ids=(zero==refzero),zero_faces=len(zero),uv_reference=hostref['uv'],
       modified_world_sha256=digest(q),modified_local_sha256=digest(v),faces_sha256=digest(f),
       change= comparison(p,q,f[changed]),old_contact=contact(p,near),new_contact=contact(q,near))
    assert np.array_equal(p[~affected],q[~affected]) and info['max_abs_xy']==0
    print('Face summary',info['change'],'materials',zones,flush=True)
    area=xyz_bounds(q[f[changed]].reshape(-1,3))
    gaps={i:aabb_gap(area,i)for i in range(1,len(spec))}
    assert min(gaps.values())>0
    info['modified_areas_to_other_21_AABB_lower_bound_BU']=gaps
    info['modified_areas_to_bridge_z_lower_bound_BU']=float(np.load(STAGE/'clasp/bridge.npz')['verts'][:,2].min()-area[1][2])
    with Engine() as e:
        info['local']=audit_shell(Object('host local',v,f),changed,e,True)
        info['world']=audit_shell(Object('host world',q,f),changed,e,False)
    assert key==sha(path)
    dst='soles_'+key[:12]+'.json';write(dst,info)
    print('Recorded',dst)
if __name__=='__main__':run(STAGE/'soles/patch.npz')
