"""Compare the C26B boot correction to the read-only C26 host, including UV splits."""
import hashlib, json, subprocess, tempfile, sys
from shape import ROOT,read,unit,norm,compare,np

def angles(x,y):
    return np.rad2deg(np.arccos(np.clip(np.sum(x*y,axis=-1),-1.,1.)))

def digest(path):
    with path.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()

def cut(p,axis,level):
    """Exact triangles/plane intersection. The two remaining axes are XY, YZ or XZ."""
    h=p[:,:,axis]-level
    which=(h>=0)!=(h[:,[1,2,0]]>=0)
    i,j=np.nonzero(which)
    k=(j+1)%3
    t=(h[i,j]/(h[i,j]-h[i,k]))[:,None]
    sec=p[i,j]+t*(p[i,k]-p[i,j])
    return np.delete(sec,axis,1).reshape(-1,2,2).tolist()

def seam_dihedrals(c,inv):
    f=c["f"]
    edges=np.sort(inv[f][:,[[0,1],[1,2],[2,0]]],axis=-1).reshape(-1,2)
    key=edges[:,0].astype(np.int64)*len(inv)+edges[:,1]
    order=key.argsort()
    ii=np.flatnonzero(np.diff(key[order])==0)
    a,b=order[ii]//3,order[ii+1]//3
    active=c["active"]
    keep=active[a]|active[b]
    a,b=a[keep],b[keep]
    assert ((np.bincount(np.r_[a,b],minlength=len(f))[active])==3).all()
    result={"edges":int(len(a))}
    for phase in ("before","after"):
        t=c[phase][f]
        n=unit(np.cross(t[:,1]-t[:,0],t[:,2]-t[:,0]))
        angle=angles(n[a],n[b])
        result[phase]={"median":float(np.median(angle)),"p99":float(np.percentile(angle,99)),
                       "max":float(angle.max()),"over25":int(np.count_nonzero(angle>25))}
    return result

def run():
    with np.load(ROOT/'patch.npz') as q:
        ids,co=q['ids'],q['co']
    with np.load(ROOT/'normals.npz') as q:
        ni,nr,w=q['ids'],q['normals'],q['weight']
    assert ids.dtype==np.int32 and ni.dtype==np.int32 and co.dtype==np.float32
    assert np.min(np.diff(ids))>0 and np.min(np.diff(ni))>0
    assert np.isin(ids,ni).all() and np.all((w>=0)&(w<=1))
    assert np.max(abs(norm(nr)-1.))<2.e-7
    c=compare(ids,co)
    p,h,sel,f,loc,active=(c[k] for k in ("before","after","sel","f","loc","active"))
    assert np.array_equal(p[:,:2],h[:,:2]) and h[:,2].min()==0
    assert np.all(np.isfinite(h)) and (c["ratio"]>0.).all() and (c["angle"]<90).all()
    vals,iv,inv=np.unique(p,axis=0,return_index=True,return_inverse=True)
    inv=inv.reshape(-1)
    assert np.array_equal(h[iv][inv],h)
    assert len(vals)==len(np.unique(h,axis=0))
    changed=p[:,2]!=h[:,2]
    assert np.array_equal(sel[changed],ids)
    # Check that no triangle incident to a changed host vertex was cropped.
    tag=np.zeros(len(read('co')),dtype=np.int32)
    tag[ids]+=1
    tag[ni]+=2
    host_tri=tag[read('faces')]
    assert np.array_equal(np.flatnonzero((host_tri&1).any(axis=1)),loc[active])
    nmask=np.flatnonzero((host_tri&2).any(axis=1))
    for k in ('zone','mat'):
        assert np.all(read(k)[nmask]==16)
    normals=np.zeros_like(h)
    weight=np.zeros(len(h))
    pos=np.searchsorted(sel,ni)
    normals[pos]=nr
    weight[pos]=w
    assert np.array_equal(normals[iv][inv],normals)
    assert np.array_equal(weight[iv][inv],weight)
    t=h[f]
    face_n=unit(np.cross(t[:,1]-t[:,0],t[:,2]-t[:,0]))
    ns=normals[f]
    visible=weight[f]>0
    dot=np.sum(face_n[:,None,:]*ns,axis=-1)[visible]
    assert dot.min()>0.
    adjacent=angles(ns,np.roll(ns,1,axis=1))[visible&np.roll(visible,1,axis=1)]
    dz=h[:,2]-p[:,2]
    summary=dict(patch_sha256=digest(ROOT/'patch.npz'),normals_sha256=digest(ROOT/'normals.npz'),
                 xyz_units="BU",vertices=len(ids),faces=int(active.sum()),normals=len(ni),
                 face_slot=16,region=16,unchanged_XY=True,unchanged_coordinate_classes=True,
                 revised_source_z_max=float(p[changed,2].max()/1000),
                 delta_z_range=(np.array([dz.min(),dz.max()])/1000).tolist(),
                 area_ratio_min=float(c['ratio'].min()),
                 change_normal_deg_max=float(c["angle"].max()),
                 dihedral_deg=seam_dihedrals(c,inv),
                 normal_dot_face_min=float(dot.min()),
                 normal_neighbor_deg_p99=float(np.percentile(adjacent,99)))
    rows=[]
    x,y,z=p.T
    for sign,label in [(-1,"right"),(1,"left")]:
        choice=sign*y>0
        idx=np.where(choice)[0]
        low=idx[z[choice].argmin()]
        old_bump=choice&(z<.5)
        side=dict(before_low=(p[low]/1000).tolist(),after_at_same_point=(h[low]/1000).tolist(),
                  original_below_0_0005=int(old_bump.sum()),
                  after_bump_min=float(h[old_bump,2].min()/1000),
                  vertices_on_ground=int((choice&(h[:,2]==0)).sum()),regions={})
        assert np.array_equal(p[choice&(x>36.7)&(x<43.9)],h[choice&(x>36.7)&(x<43.9)])
        tri=f[choice[f].all(1)]
        side['arch_clearance']=float(h[choice&(x>36.7)&(x<43.9),2].min()/1000)
        ground=tri[(h[tri,2]==0).all(1)]
        for name,region,original_region in [('heel',x<36.,x<0.),('ball',x>46.,x>46.)]:
            section=ground[region[ground].all(1)]
            v=h[section]
            cp=np.cross(v[:,1]-v[:,0],v[:,2]-v[:,0])
            assert np.all(cp[:,2]<0.) and h[choice&original_region,2].min()==0
            side['regions'][name]=dict(faces=len(section),area_BU2=float(norm(cp).sum()/2e6),
                                       min_xyz=(v.min(axis=(0,1))/1000).tolist(),max_xyz=(v.max(axis=(0,1))/1000).tolist(),
                                       before_check_zmin=float(p[choice&original_region,2].min()/1000),
                                       after_check_zmin=float(h[choice&original_region,2].min()/1000),
                                       median_contact_extension=float(np.median(p[choice&region&(h[:,2]==0),2])/1000))
        summary[label]=side
        rows.append(dict(center=p[low].tolist(),new=h[low].tolist(),oldHeel=cut(p[tri],0,x[low]),
                         heel=cut(h[tri],0,x[low]),oldLong=cut(p[tri],1,sign*66.),
                         longitudinal=cut(h[tri],1,sign*66.),outline=cut(h[tri],2,8.9),
                         contact=h[ground,:2].tolist(),count=len(ground)))
    (ROOT/'check.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(summary,ensure_ascii=False,indent=2))
    if '--chart' in sys.argv:
        with tempfile.TemporaryDirectory(dir=ROOT) as d:
            subprocess.run(['swift','-module-cache-path',d,'profile.swift'],
                           input=json.dumps(rows).encode(),check=True,cwd=ROOT)
if __name__=='__main__':run()
