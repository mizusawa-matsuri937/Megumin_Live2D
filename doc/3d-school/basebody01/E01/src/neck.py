"""Build an independent E01 socket from the approved A03 neck, in world BU.

The input is the small shell extract. Never loads or writes a master file.
From E01 run python3 -B src/neck.py to rebuild and test the two-level interface.
Use the optional --check-support to measure the actual evaluated body skin.
"""
import sys
import json
import hashlib
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'research/neck'
TAU = 2*np.pi
CUT = float(np.float32(.9384972))
BASE = .930
CX = np.array([.0421, 0.])
THETA = np.arange(32)*TAU/32
ZCONTROL = np.array([.938,.936,.934,.932])
SEAM = .93621


def polar(th):
    return np.stack((np.cos(th), np.sin(th)),axis=-1)


def ang(xy):
    return np.arctan2(xy[:,1],xy[:,0]) % TAU


def rays(xy, th):
    """Interpolated polygon/ray crossing, assuming star-shaped section."""
    a = ang(xy)
    order = np.argsort(a)
    i = np.searchsorted(a[order],th % TAU)
    b, c = xy[order[i-1]], xy[order[i%len(xy)]]
    d = polar(th)
    def cross(r,s):
        return r[:,0]*s[:,1]-r[:,1]*s[:,0]
    return cross(b,c)/cross(d,c-b)


def ring(points, z):
    return np.column_stack((points,np.full(len(points),z)))


def section(v, f, z):
    u = v[f,2] > z
    tris = f[(u.sum(1)>0)&(u.sum(1)<3)]
    p, q = v[tris],v[np.roll(tris,-1,axis=1)]
    k = (p[:,:,2]>z) & (q[:,:,2]<=z)
    a,b = p[k],q[k]
    assert len(a)==len(tris)
    return a[:,:2]+(b-a)[:,:2]*((z-a[:,2])/(b[:,2]-a[:,2]))[:,None]


def boundaries(f):
    e = np.concatenate((f[:,[0,1]],f[:,[1,2]],f[:,[2,0]]))
    _, k, count = np.unique(np.sort(e,axis=1),axis=0,return_counts=True,return_index=True)
    assert count.max()<=2
    return e[k[count==1]]


def source():
    with np.load(ROOT/'work/shell.npz') as s:
        src_v = s['V']
        src_i = np.flatnonzero(s['I']==22)
        src_f = s['F'][src_i]
    v, f = np.unique(src_v[src_f].reshape(-1,3),axis=0,return_inverse=True)
    f = f.reshape(-1,3)
    v = v.astype('d')
    boundary = boundaries(f)
    high = boundary[v[boundary,2].max(1)>CUT]
    assert len(high)==4
    # Tiny interior lid aperture. The UV-split triangle has one free tip.
    # Keep every point, redistribute the six-triangle fan into eight faces.
    local = {k: np.flatnonzero((v==src_v[k]).all(1)).item()
             for k in (928568,928565,928566,928569)}
    a,b,p,q = map(local.get,(928568,928565,928566,928569))
    assert set(high.ravel())=={a,b,p,q}
    assert (f==q).sum()==1 and (f==p).sum()==5
    t = ((f==p)|(f==q)).any(1)
    nxt = {int(i):int(j) for i,j in boundaries(f[t])}
    outer = [a]
    while nxt[outer[-1]]!=a:
        outer.append(nxt[outer[-1]])
    assert len(outer)==6 and outer[1]==b
    _,_,c,d,e,g = outer
    patch = np.array([[a,b,p],[b,c,p],[g,a,p],[c,d,q],[d,e,q],[e,g,q],[g,p,q],[p,c,q]])
    normals = np.cross(v[patch[:,1]]-v[patch[:,0]],v[patch[:,2]]-v[patch[:,0]])
    assert (normals[:,2]>0).all()
    audit = dict(aperture_v_ids=sorted(local),aperture_face_ids=src_i[t].tolist(),
                 adjacent_gap_BU=float(np.linalg.norm(v[p]-v[q])),replacement_count=len(patch),
                 replacement_min_normal_z=float(np.min(normals[:,2]/np.linalg.norm(normals,axis=1))))
    f = np.vstack([f[~t],patch])
    assert (v[boundaries(f),2].max()<CUT)
    return v,f,audit


def clip(v,f):
    """Exact half-space cap cut. Cache edge crossing points independent of winding."""
    pts = v.tolist()
    shared = {}
    def interp(i,j):
        k = tuple(sorted((i,j)))
        if k not in shared:
            shared[k]=len(pts)
            p,q = v[i],v[j]
            pts.append(p+(q-p)*(CUT-p[2])/(q[2]-p[2]))
        return shared[k]
    inside = v[:,2]>CUT
    m = inside[f].sum(1)
    faces = f[m==3].tolist()
    for tri in f[(m==1)|(m==2)]:
        border=[]
        for i,j in zip(tri,np.roll(tri,-1)):
            if inside[i]:
                border.append(i)
            if inside[i]!=inside[j]:
                border.append(interp(i,j))
        if len(border)==4:
            p,q,r,s=np.array(pts[border[0]]),np.array(pts[border[1]]),np.array(pts[border[2]]),np.array(pts[border[3]])
            if np.linalg.norm(p-r)>np.linalg.norm(q-s):
                border=border[1:]+border[:1]
        for k in range(1,len(border)-1):
            faces.append([border[0],border[k],border[k+1]])
    ids,cf=np.unique(faces,return_inverse=True)
    cv=np.array(pts)[ids]
    cf=cf.reshape(-1,3)
    b=boundaries(cf)
    assert len(b)==len(shared) and np.all(cv[b,2]==CUT)
    idx = b[:,0]
    idx = idx[np.argsort(ang(cv[idx,:2]-CX))]
    assert set(map(tuple,b))==set(zip(idx,np.roll(idx,-1)))
    return cv,cf,idx


def controls(v,f):
    """Upper tangent from measured horizontal cuts, lower target is inferred.

    Deconvolve the regular cyclic cubic control polygon once around the ring
    and correct axial curvature through the middle two rows. A small inward
    offset on the top ring places the cover directly inside the plug.
    """
    t = np.arange(512)*TAU/512
    def smooth_r(z):
        xy=section(v,f,z)-CX
        r=rays(xy,t)
        spectrum=np.fft.rfft(r)
        spectrum[13:]=0
        return np.fft.irfft(spectrum,n=len(t))
    start = smooth_r(CUT)
    tangent = (smooth_r(CUT+.00072)-start)/.00072
    def endpoint(z):
        center=np.array([.0398+.275*(z-BASE),0.])
        radii=np.array([.0244-.17*(z-BASE),.02425-.56*(z-BASE)])
        return rays(center+polar(t)*radii-CX,t)
    last = endpoint(BASE)
    end_tangent=(endpoint(BASE+.0001)-endpoint(BASE-.0001))/.0002
    def profile(z):
        d=BASE-CUT
        u=(z-CUT)/d
        r=(2*u**3-3*u**2+1)*start+(u**3-2*u**2+u)*d*tangent
        r+=(-2*u**3+3*u**2)*last+(u**3-u**2)*d*end_tangent
        return CX+polar(t)*r[:,None]
    M=np.eye(32)
    M=(4*M+np.roll(M,1,0)+np.roll(M,-1,0))/6
    def ideal(z):
        xy=profile(z)
        c=(xy.min(0)+xy.max(0))*.5
        return c+polar(THETA)*rays(xy-c,THETA)[:,None]
    ctrl=[]
    for j,z in enumerate(ZCONTROL):
        xy=ideal(z)
        if j:
            xy-=(ideal(z+.002)-2*xy+ideal(z-.002))/6
        xy=np.linalg.solve(M,xy)
        xy-=polar(THETA)*(.000235 if not j else 0.)
        ctrl.append(ring(xy,z))
    return np.array(ctrl),profile


def smooth_rows(ctrl):
    """Two uniform Catmull–Clark steps with regular valence-four rows."""
    p=ctrl[0,:,:2]
    c=(p.min(0)+p.max(0))*.5
    xy=np.concatenate(([ring(c+.88*(p-c),.9405),ring(c+.96*(p-c),.9395)],ctrl,
                       [ring([.0398,0.]+polar(THETA)*[.0245,.0244],.930)]))
    for _ in range(2):
        transverse=np.empty((len(xy),xy.shape[1]*2,3))
        transverse[:,::2]=(np.roll(xy,1,1)+xy*6+np.roll(xy,-1,1))/8
        transverse[:,1::2]=(xy+np.roll(xy,-1,1))/2
        tmp=np.empty((len(xy)*2-1,transverse.shape[1],3))
        tmp[1::2]=(transverse[1:]+transverse[:-1])/2
        tmp[2:-2:2]=(transverse[2:]+6*transverse[1:-1]+transverse[:-2])/8
        tmp[0],tmp[-1]=transverse[0],transverse[-1]
        xy=tmp
    return xy[::-1]


def body_at(rows,z):
    i=np.searchsorted(rows[:,0,2],z)
    p,q=rows[i-1],rows[i]
    r=(z-p[0,2])/(q[0,2]-p[0,2])
    return (p*(1-r)+q*r)[:,:2]


def socket(v,f):
    ctrl,profile=controls(v,f)
    cv,cf,cut=clip(v,f)
    pts,faces=cv.tolist(),cf.tolist()
    rows=smooth_rows(ctrl)
    xy=cv[cut,:2]-CX
    th=ang(xy)
    zloop=[.93827,.93803,.93777,.93748,.93717,.93688,.93658,.93628,
           .93598,.93569,.9354,.9351,.9348,.9345,.9342,.9339,.9336,.9332,.9328,.9324,.932]
    last=cut
    for z in zloop:
        measured=rays(profile(z)-CX,th)
        # Inside the join use the predicted two-step shell as a reference,
        # allowing only a small change in tangent at the contact line.
        r=rays(body_at(rows,z)-CX,th)+.040*(z-SEAM)
        a=np.clip((z-.93680)/(.93839-.93680),0.,1.)
        a=a*a*(3-2*a)
        r+=(measured-r)*a
        if z<.9356:
            r-=210.*(.9356-z)**2
        nxt=ring(CX+r[:,None]*polar(th),z)
        idx=np.arange(len(cut))+len(pts)
        pts.extend(nxt)
        for j,k,l,m in zip(idx,np.roll(idx,-1),last,np.roll(last,-1)):
            faces.extend(((j,k,m),(m,l,j)))
        last=idx
    # Rounded-over internal end, planar closing disk faces downward.
    for frac,z in ((.79,.9317),(.60,.9315),(.37,.9315),(.16,.9315),(.065,.9315)):
        nxt=ring(CX+(cv[cut,:2]-CX)*frac,z)
        idx=np.arange(len(cut))+len(pts)
        pts.extend(nxt)
        for j,k,l,m in zip(idx,np.roll(idx,-1),last,np.roll(last,-1)):
            faces.extend(((j,k,m),(m,l,j)))
        last=idx
    center=len(pts)
    pts.append([*CX,.9315])
    faces.extend((center,k,j) for j,k in zip(last,np.roll(last,-1)))
    verts=np.asarray(pts,dtype='f')
    orig=v[v[:,2]>CUT]
    assert np.array_equal(verts[:len(orig)],orig)
    return verts,np.array(faces,dtype='i'),ctrl,rows,dict(cut_count=len(cut),
        inherited_v_count=len(orig),cut_z=CUT,cut_faces=len(cf),
        min_z=float(verts[:,2].min()),reference_v_error=0.)


def report_socket(v,f,lib):
    pts=v.astype('d')
    tri=pts[f]
    norms=np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0])
    area=np.linalg.norm(norms,axis=1)/2
    volume=np.einsum('ij,ij->i',norms,tri[:,0]).sum()/6
    e=np.concatenate([f[:,[0,1]],f[:,[1,2]],f[:,[2,0]]])
    n=len(v)
    code=lambda i,j:i.astype('int64')*n+j
    forward=code(e[:,0],e[:,1]);reverse=code(e[:,1],e[:,0])
    assert np.array_equal(np.sort(forward),np.sort(reverse))
    assert len(np.unique(forward))==len(e)
    assert len(v)-len(e)//2+len(f)==2
    assert volume>0 and np.min(area)>1.e-14
    obj=lib.Mesh(pts,f)
    check=obj.check(obj,ignore_shared=True,overlap_only=True)
    assert check['contacts']==0,check
    slices={}
    for z in [.94,.95,.96]:
        xy=section(pts,f,z)
        slices[str(z)]=dict(depth_width_BU=np.ptp(xy,axis=0).tolist(),center_xy_BU=(
            .5*(xy.min(0)+xy.max(0))).tolist())
    tilt=np.degrees(np.arctan2(slices['0.96']['center_xy_BU'][0]-slices['0.94']['center_xy_BU'][0],.02))
    return dict(vertices=len(v),faces=len(f),min_area_BU2=float(area.min()),volume_BU3=float(volume),
        boundary_edges=0,invalid_edges=0,euler=2,self_check=check,slices=slices,tilt_deg=float(tilt))


def interface(v,f,body_v,body_f,lib,seam):
    x=lib.Mesh(v,f)
    y=lib.Mesh(body_v,body_f)
    check,sample=x.check(y,overlap_only=True,contact_cap=50000)
    i,j=sample[:,:2].T.astype(int)
    assert len(i)==check['contacts']
    a=v[f[i]].astype('d')
    b=body_v[body_f[j]].astype('d')
    loops=seam(a,b)
    def unit(t):
        n=np.cross(t[:,1]-t[:,0],t[:,2]-t[:,0])
        return n/np.linalg.norm(n,axis=1)[:,None]
    u,w=unit(a),unit(b)
    angles=np.rad2deg(np.arccos(np.clip(np.sum(u*w,axis=1),-1.,1.)))
    return dict(contact=check,loops=loops,facet_angle_deg_median_p95_max=np.percentile(angles,[50,95,100]).tolist())


def predicted(rows,diagonal):
    N=rows.shape[1]
    idx=np.arange(rows.size//3).reshape(-1,N)
    a,b=idx[:-1].ravel(),np.roll(idx[:-1],-1,1).ravel()
    c,d=b+N,a+N
    f=np.vstack((np.column_stack((a,b,c)),np.column_stack((a,c,d)))) if diagonal else np.vstack((
      np.column_stack((a,b,d)),np.column_stack((b,c,d))))
    return rows.reshape(-1,3).astype('f').astype('d'),f


def main():
    from hair_check import _geom,_seam
    OUT.mkdir(parents=True,exist_ok=True)
    lib=_geom()
    if '--check-support' in sys.argv:
        for mode in ('K','S'):
            data=ROOT/f'work/support_{mode}.npz'
            ref=OUT/'socket_tangent.npz'
            with np.load(ref) as saved,np.load(data) as support:
                p,q=support['body_v'],support['body_f']
                q=q[(p[q,2].max(1)>.931)]
                report=interface(saved['V'],saved['F'],p,q,lib,_seam)
                socket_mesh=lib.Mesh(saved['V'],saved['F'])
                shirt=lib.Mesh(support['shirt_v'],support['shirt_f'])
                report['shirt']=socket_mesh.check(shirt)
                report['body_array_sha256']=hashlib.sha256(np.ascontiguousarray(p).view(np.uint8)).hexdigest()
                report['socket_sha256']=hashlib.sha256(ref.read_bytes()).hexdigest()
            print(mode, report['loops']['single_loop'],report['shirt']['distance_BU'])
            assert report['loops']['single_loop'] and report['shirt']['contacts']==0
            (OUT/f'support_{mode}.json').write_text(json.dumps(report,indent=2)+'\n')
        return
    v,f,aperture=source()
    sv,sf,rings,rows,metadata=socket(v,f)
    report=report_socket(sv,sf,lib)
    report.update(metadata,internal_lid=aperture)
    report['predicted_join']=[interface(sv,sf,*predicted(rows,d),lib,_seam) for d in (False,True)]
    print(json.dumps(report,indent=2))
    assert all(r['loops']['single_loop'] for r in report['predicted_join'])
    np.savez_compressed(OUT/'socket.npz',V=sv,F=sf,rings=rings)
    report['sha256']=hashlib.sha256((OUT/'socket.npz').read_bytes()).hexdigest()
    (OUT/'check.json').write_text(json.dumps(report,indent=2)+'\n')


def match_normals(neck_object,body_object):
    """Transfer the evaluated lower neck's smooth normals only near the overlap.

    Geometry, UVs, tangents, surface settings and the body remain untouched.
    Calculate this once before saving. Both objects must already be linked.
    """
    import bpy
    from mathutils.bvhtree import BVHTree
    bpy.context.view_layer.update()
    b=body_object.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh=neck_object.data
    def read(col,field,count=3,dtype='f'):
        a=np.empty(len(col)*count,dtype=dtype)
        col.foreach_get(field,a)
        return a.reshape(-1,count).astype('d') if dtype=='f' else a.reshape(-1,count)
    def unit(n):
        return n/np.maximum(np.linalg.norm(n,axis=1)[:,None],1.e-20)
    def world(obj):
        mat=np.array(obj.matrix_world)
        return read(obj.data.vertices,'co')@mat[:3,:3].T+mat[:3,3]
    v=world(b)
    q=world(neck_object)
    src_norm=unit(read(b.data.vertex_normals,'vector')@np.linalg.inv(np.array(b.matrix_world)[:3,:3]))
    src_tri=read(b.data.loop_triangles,'vertices',dtype='i')
    h=v[src_tri,2]
    src_tri=src_tri[(h.max(1)>.933)&(h.min(1)<.9389)]
    ids,polys=np.unique(src_tri,return_inverse=True)
    tree=BVHTree.FromPolygons(v[ids].tolist(),polys.reshape(-1,3).tolist(),all_triangles=True)
    take=np.flatnonzero((q[:,2]>.9348)&(q[:,2]<.93849))
    hits=[tree.find_nearest(tuple(p)) for p in q[take]]
    tri=src_tri[[r[2] for r in hits]]
    p=np.array([r[0] for r in hits])
    a,c,d=v[tri].transpose(1,0,2)
    e,g=c-a,d-a
    n=np.cross(e,g)
    dot=lambda w,r:(w*r).sum(1)
    den=dot(n,n)
    t=dot(np.cross(p-a,g),n)/den
    u=dot(np.cross(e,p-a),n)/den
    weights=np.clip(np.column_stack([1.-t-u,t,u]),0.,1.)
    target=unit(np.einsum('ij,ijk->ik',weights,src_norm[tri]))
    target=unit(target@np.array(neck_object.matrix_world)[:3,:3])
    z=q[take,2]
    def ramp(s):
        x=np.clip(s,0.,1.)
        return x*x*(3-2*x)
    alpha=(ramp((z-.9348)/.00056)*ramp((.93849-z)/.00175))[:,None]
    normal=unit(read(mesh.vertex_normals,'vector'))
    before=normal[take].copy()
    normal[take]=unit(before+alpha*(target-before))
    # Zeros mean auto normals. This avoids touching the approved upper profile.
    custom=np.zeros_like(normal)
    custom[take]=normal[take]
    mesh.normals_split_custom_set_from_vertices(custom.tolist())
    mesh.update()
    bpy.context.view_layer.update()
    corner=read(mesh.corner_normals,'vector')
    loop=read(mesh.loops,'vertex_index',1,'i').ravel()
    encoded=np.zeros_like(normal)
    np.add.at(encoded,loop,corner)
    encoded=unit(encoded)
    active=alpha[:,0]>.99999
    def stats(sample):
        cos=dot(unit(sample[active]),target[active])
        return np.percentile(np.rad2deg(np.arccos(np.clip(cos,-1.,1.))),[50,95,100]).tolist()
    assert len(take) and active.any() and np.isfinite(normal).all()
    return dict(vertices_transferred=len(take),fully_weighted=int(active.sum()),
                transfer_z_BU=[float(z.min()),float(z.max())],
                original_angle_to_target_deg_median_p95_max=stats(before),
                stored_angle_to_target_deg_median_p95_max=stats(encoded[take]))


def verify_socket(neck_object,body_object,out=None):
    """Read-only check of the actual neck and torso after Blender reload.

    This is the lower join only. The upper head/skin loop and hair distances
    are tested independently by hair_check.check.
    """
    import bpy,hair_check
    graph=bpy.context.evaluated_depsgraph_get()
    neck=neck_object.evaluated_get(graph)
    body=body_object.evaluated_get(graph)
    u,t,_=hair_check._mesh(neck)
    v,f,_=hair_check._mesh(body)
    ref=np.load(OUT/'socket_tangent.npz')
    same_faces=np.array_equal(ref['F'],t)
    max_error=float(np.abs(ref['V']-u).max()) if u.shape==ref['V'].shape else None
    keep=np.flatnonzero(v[f,2].max(1)>.931)
    lib=hair_check._geom()
    audit=report_socket(u,t,lib)
    audit.update(name=neck_object.name,body=body_object.name,
                 ref_faces_identical=same_faces,ref_max_coordinate_error_BU=max_error,
                 reference_sha256=hashlib.sha256((OUT/'socket_tangent.npz').read_bytes()).hexdigest())
    res=interface(u,t,v,f[keep],lib,hair_check._seam)
    x,y=lib.Mesh(u,t),lib.Mesh(v,f[keep])
    _,pairs=x.check(y,overlap_only=True,contact_cap=res['contact']['contacts'])
    i,j=pairs[:,:2].T.astype('i')
    j=keep[j]
    T,U=u[t[i]],v[f[j]]
    first=hair_check._cross_edges(T,U)
    second=hair_check._cross_edges(U,T)
    indices=np.r_[first[0],second[0]]
    def corners(obj,rows):
        m=obj.data
        m.calc_loop_triangles()
        loops=hair_check._arr(m.loop_triangles,'loops',3,np.int32)[rows]
        data=hair_check._arr(m.corner_normals,'vector')[loops].astype('d')
        return data@np.linalg.inv(np.array(obj.matrix_world)[:3,:3])
    def shade(point,tris,normals):
        a,b,c=tris.transpose(1,0,2)
        e,g=b-a,c-a
        dot=lambda r,s:(r*s).sum(1)
        n=np.cross(e,g)
        den=dot(n,n)
        w0=dot(np.cross(point-a,g),n)/den
        w1=dot(np.cross(e,point-a),n)/den
        w=np.column_stack((1.-w0-w1,w0,w1))
        r=np.einsum('ij,ijk->ik',w,normals)
        return r/np.linalg.norm(r,axis=1)[:,None]
    if len(i)>0 and np.array_equal(np.sort(indices),np.repeat(np.arange(len(i)),2)):
        edges=np.concatenate((first[1],second[1]))[np.argsort(indices)].reshape(-1,2,3)
        nu,nv=corners(neck,i),corners(body,j)
        angles=[]
        for p in (edges[:,0],edges[:,1],edges.mean(1)):
            a=shade(p,T,nu)
            b=shade(p,U,nv)
            angles.extend(np.rad2deg(np.arccos(np.clip((a*b).sum(1),-1.,1.))).tolist())
        res['smooth_normal_angles_deg_median_p95_max']=np.percentile(angles,[50,95,100]).tolist()
        res['surface_samples']=len(angles)
    audit['join']=res
    audit['ok']=bool(same_faces and max_error==0. and res['loops']['single_loop'] and
                     'smooth_normal_angles_deg_median_p95_max' in res)
    if out is not None:
        Path(out).write_text(json.dumps(audit,indent=2,ensure_ascii=False)+'\n')
    return audit


if __name__=='__main__':
    main()
