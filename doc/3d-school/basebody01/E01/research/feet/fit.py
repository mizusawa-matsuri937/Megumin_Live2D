"""Measure the A03 boot shell against E01's assembled 2-subdiv surface.

Optional static estimates for an independent insole are probes only.
No character geometry, shape key or scene is modified.
"""
import sys,json,hashlib
from pathlib import Path
import numpy as np
from boot_sections import boot,plane
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]; sys.path.insert(0,str(ROOT/'src'))
from hair_check import _geom,_compact
from feet import TOES,WEB

def foot_surface(path,sign):
    body=np.load(path)
    v,f=body['body_v'],body['body_f']
    keep=(sign*v[f[:,0],1]>0)&(v[f,2].min(1)<.122)
    return _compact(v,f[keep])

def smooth(a):
    x=np.clip(a,0,1);return x*x*(3-2*x)

def seat(v,angle_deg=6,root_lift=.00285):
    """Rigid ankle pitch blended into the shin. Toe platform returns to flat."""
    x,y,z=np.asarray(v,dtype='f8').T
    w=1-smooth((z-.043)/.041)
    tx=np.maximum(0,x-.073)
    a=np.deg2rad(angle_deg)*w
    dx=x-.0185
    dz=z-.054
    ca,sa=np.cos(a),np.sin(a)
    return np.stack([.0185+dx*ca+dz*sa+(1-ca)*tx,y,.054+dz*ca-(dx-tx)*sa+root_lift],axis=-1)

def pstr(pts):
    return np.asarray(pts).round(9).tolist()

def ranges(q):
    return pstr([q.min(0),q.max(0)])

def results(V,F,case,test):
    mesh=tri.Mesh(V,F)
    contacts=mesh.check(test)
    selftest=mesh.check(mesh,ignore_shared=True,overlap_only=True)
    print(case,contacts.get('distance_BU'),contacts.get('point_a'),contacts['cross'],selftest['contacts'],flush=True)
    return dict(label=case,foot_faces=len(F),outer_shell=contacts,self_contact=selftest,
                XYZ_bounds=ranges(V),length_x=float(np.ptp(V[:,0])),width_y=float(np.ptp(V[:,1])))

def ray_to_front(v,f,tip):
    # Closest +X intersection from one fixed toe point. This is downstream
    # of the physical surface, and smaller than a bounding-box subtraction.
    q=v[f]
    u=q[:,1,1:]-q[:,0,1:]; w=q[:,2,1:]-q[:,0,1:]; t=tip[1:]-q[:,0,1:]
    def det(a,b):
        return a[:,0]*b[:,1]-a[:,1]*b[:,0]
    with np.errstate(divide="ignore",invalid="ignore"):
        d=det(u,w); a=det(t,w)/d; b=det(u,t)/d
        x=(1-a-b)*q[:,0,0]+a*q[:,1,0]+b*q[:,2,0]
        ok=(a>=0)&(b>=0)&(a+b<=1)&(x>tip[0])
    hx=float(x[ok].min())
    return dict(tip_BU=pstr(tip),front_x=hx,forward_clearance_BU=hx-float(tip[0]),
                x_bounds_delta_BU=float(v[:,0].max()-tip[0]))

def supports(p):
    ans={}
    for label,x0,x1 in [('heel',-.012,.03),('arch',.039,.045),('ball',.060,.075),('toes',.085,.120)]:
        zone=p[(p[:,0]>=x0)&(p[:,0]<x1)]
        h=zone[:,2].min()
        below=zone[zone[:,2]<h+.00001]
        mean=below.mean(0);mean[2]=h
        ans[label]=dict(minz=float(h),xyz=pstr(mean),samples=int(len(below)),bounds=ranges(below))
    return ans

def inspect(sign,path):
    name='L' if sign>0 else 'R'
    X,f,i=boot(sign); test=tri.Mesh(X,f)
    B,T=foot_surface(path,sign)
    out=dict(sign=sign,source_boot_materials=[12,16,46],boot_triangles=len(f),boot_bounds=ranges(X))
    out['support_plane_Z']=float(B[:,2].min())
    out['stand']=results(B,T,'flat',test)
    out['stand']['supports']=supports(B)
    out['ankle_estimate']=[.0185,.0668 if sign>0 else -.0675,.054]
    out['MTP_estimate']=[[x*.001,sign*((66.7 if sign>0 else 67.4)+WEB[2*j+1,1])*.001,z*.001]
                         for j,(x,z) in enumerate([(74,25.4),(75,25.3),(72.3,25.1),(68.5,24.9),(64.5,24.6)])]
    out['heel_pitch']=dict(angle_deg=6,root_lift=.00285)
    Q=seat(B)
    out['boot_probe']=results(Q,T,'boot',test)
    out['boot_probe']['supports']=supports(Q)
    out['boot_probe']['height_at_flat_anchors']={}
    out['sole_material_transition']={}
    for label in ('heel','ball','toes'):
        h=np.asarray(out['stand']['supports'][label]['xyz'])
        pos=seat(h)
        out['boot_probe']['height_at_flat_anchors'][label]=pstr(pos)
        Xcut=plane(X,f[i==46],0,pos[0])[:,2]
        out['sole_material_transition'][label]=dict(x=float(pos[0]),z_min=float(Xcut.min()),z_max=float(Xcut.max()))
    for key,U in [('stand',B),('boot_probe',Q)]:
        out[key]['front_ray']=ray_to_front(X,f,U[U[:,0].argmax()])
        toe_mesh=tri.Mesh(U,T[U[T,0].max(1)>.080])
        out[key]['toe_to_boot']=toe_mesh.check(test)
        lower=tri.Mesh(U,T[U[T,2].min(1)<.115])
        out[key]['lower_to_boot']=lower.check(test)
    out['angle_comparison']=[]
    for deg in (4,6,8):
        probe=seat(B,angle_deg=deg)
        foot=tri.Mesh(probe,T)
        toe=tri.Mesh(probe,T[B[T,0].max(1)>.080])
        spacing=foot.check(test)
        contact=foot.check(foot,ignore_shared=True,overlap_only=True)
        gap=toe.check(test)
        item=dict(pitch_deg=deg,root_lift=.00285,outer_shell=spacing,self_contact=contact,
                  toe_cut='one or more face vertices originally beyond X=.080',toe_gap=gap)
        for zone in ('heel','ball'):
            pt=seat(np.array(out['stand']['supports'][zone]['xyz']),angle_deg=deg)
            z=plane(X,f[i==46],0,pt[0])[:,2]
            item[zone]=dict(anchor=pstr(pt),seam=[float(z.min()),float(z.max())],
                            above_seam_top=float(pt[2]-z.max()))
        item['heel_to_ball']=item['heel']['anchor'][2]-item['ball']['anchor'][2]
        out['angle_comparison'].append(item)
    out['flat_height_heads']=(1.1555-.018)/.205
    out['outer_shell_planes']={}
    for z in [.120,.090,.054,.030,.018]:
        q=plane(X,f,2,z)
        out['outer_shell_planes'][str(z)]=dict(boot_xy=ranges(q[:,:2]))
        if .018<z:
            rs=plane(B,T,2,z)
            out['outer_shell_planes'][str(z)]['foot_xy']=ranges(rs[:,:2])
    return out

if __name__=='__main__':
    path=Path(sys.argv[1]) if len(sys.argv)>1 else ROOT/'work/support_K.npz'
    tri=_geom()
    d=dict(units='BU',surface=path.name,sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
           method='A03 material 12/16/46 external shell, A02 double-precision triangle BVH. Foot surface is the same-side E01 body crop, any vertex below Z=.122. No original boot insole surface is known. Pitch probe and MTP pivots are estimates.')
    for sign,k in [(1,'L'),(-1,'R')]:
        d[k]=inspect(sign,path)
    (HERE/'support.json').write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n')
