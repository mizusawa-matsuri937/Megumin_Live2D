"""Audit paired A02 locks via unmodified D02 material coordinates. No source writes."""
from pathlib import Path
import csv, json, hashlib, argparse
import tempfile, ctypes as C, subprocess
import numpy as np
Q=Path(__file__).resolve().parent
A=Q.parents[1]
W=A/'work'
M=np.array(json.loads((A/'records/transforms.json').read_text())['fit'])
S=np.linalg.norm(M[:3,0])
H=S*(.980712890625-.37295612692832947)
CHIN=float((M@np.array([.20603791,.00030545576,.37295612692832947,1]))[2])
CLOTH={1:'shirt',6:'loop',7:'collar',8:'knot',9:'tie',10:'backplate',11:'shawl',12:'lining',13:'braid1',14:'braid2',15:'ribbonR',16:'ribbonL',17:'clasp',18:'claspclip'}
def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def module():
    with tempfile.TemporaryDirectory(dir=Q) as t:
        lib=Path(t)/'contact.dylib'
        subprocess.run(['clang++','-O3','-std=c++17','-dynamiclib',str(Q/'contact.cpp'),'-o',str(lib)],check=True,cwd=Q)
        dll=C.CDLL(str(lib))
    p=C.c_void_p
    for name,args,ret in [('newbvh',[p,C.c_int,p,C.c_int],p),('freebvh',[p],None),('checkbvh',[p,p,C.c_int,p,C.c_int,p],None),('dsu',[C.c_int,p,C.c_int,p],None)]:
        f=getattr(dll,name); f.argtypes=args;f.restype=ret
    return dll
D=module()
def norm(v):
    return np.linalg.norm(v,axis=-1)
def unit(v):
    return v/np.maximum(norm(v)[...,None],1.e-15)
def unshared(v,b,f):
    # Merge spatial seams in the source only and require all seam copies to move together.
    a,first,inv,count=np.unique(v,axis=0,return_index=True,return_inverse=True,return_counts=True)
    inv=inv.reshape(-1)
    residual=norm(b-b[first[inv]])
    assert residual.max()<1.e-7,'split seam'
    # Preserve Blender's first occurrence to disambiguate a flat two-vertex left tip.
    order=np.argsort(first); remap=np.empty_like(order);remap[order]=np.arange(len(order))
    return a[order],b[first[order]],remap[inv[f]].astype('i'),count[order],residual
def mesh_source(patch):
    d=np.load(W/'head.npz'); v=d['v']; f=d['f']; ids=d['ids']; mat=d['matrix']
    with np.load(patch) as patch:
        rows=np.searchsorted(ids,patch['ids'])
        assert (ids[rows]==patch['ids']).all()
        v2=v.copy()
        v2[rows]=(patch['co'].astype(float)@mat[:3,:3].T+mat[:3,3]).astype('f')
        roundoff=norm(v2[rows]-patch['v']).max()
    subset=v[:,2]<.405
    f=f[subset[f].all(1)]
    assert np.all(subset[rows])
    f=(np.cumsum(subset)-1)[f]
    a,b,f,c,r=unshared(v[subset],v2[subset],f)
    labels=np.zeros(len(a),'i')
    D.dsu(len(a),labels.ctypes.data,len(f),f.ctypes.data)
    tips=[np.where(a[:,1]*side>0,a[:,2],np.inf).argmin() for side in (-1,1)]
    assert labels[tips[0]]!=labels[tips[1]]
    changed=norm(b-a)>0
    assert np.isin(labels[changed],labels[tips]).all()
    for side,tip in zip('RL',tips):
        mask=labels==labels[tip]; faces=f[mask[f[:,0]]]
        ix=(np.cumsum(mask)-1)[faces]
        x=a[mask].astype(float);y=b[mask].astype(float)
        to_world=lambda v:v@M[:3,:3].T+M[:3,3]
        root=x[:,2]>=.400
        assert root.any() and not np.any(changed[mask][root])
        yield side,to_world(x),to_world(y),ix,x[:,2],dict(
            d02_vertices=int(c[mask].sum()),unique_vertices=len(x),
            moving_unique_vertices=int(changed[mask].sum()),n_fixed_root=int(root.sum()),
            max_root_displacement_BU=float(norm(y[root]-x[root]).max()*S),
            max_copied_uv_seam_divergence_BU=float(r.max()*S),co_to_world_error_BU=float(roundoff*S))
class Mesh:
    def __init__(self,v,f):
        used,inv=np.unique(f,return_inverse=True)
        v=np.ascontiguousarray(v[used],dtype='d')
        f=np.ascontiguousarray(inv.reshape(-1,3),dtype='i')
        self.ptr=D.newbvh(v.ctypes.data,len(v),f.ctypes.data,len(f))
    def __del__(self):
        if getattr(self,'ptr',None):D.freebvh(self.ptr)
    def closest(self,b):
        out=np.empty(18,'d')
        D.checkbvh(self.ptr,b.ptr,0,out.ctypes.data,0,None)
        return int(out[0]),float(out[3]),int(out[5]),out[6:9],out[9:12]
def garments():
    verts=[];faces=[];ids=[];n=0
    for k in CLOTH:
        d=np.load(W/f'body{k:02d}.npz')
        v=d['v'];f=d['f']
        if k==1:f=f[d['mat']!=22]
        # A broad crop. Labels not the actual touched face are remapped by Mesh.
        lo=[-.025,-.12,.765];hi=[.16,.12,1.0]
        keep=np.all((v>lo)&(v<hi),1)
        f=f[keep[f].any(1)]
        if len(f)==0:continue
        ui,ix=np.unique(f,return_inverse=True)
        verts.append(v[ui]);faces.append(ix.reshape(-1,3)+n)
        n+=len(ui)
        ids.extend([k]*len(f))
    return Mesh(np.vstack(verts),np.vstack(faces)),np.array(ids)
def polygon_measure(a,b):
    # Oriented line integral uses the original rings. For nonplanar deformed material
    # contours, map the same source-area barycentric weights to the new positions.
    w=norm(a[:,1]-a[:,0])
    if np.any(w==0):
        sel=w>0; w=w[sel]; a=a[sel]; b=b[sel]
    x=a.mean(1);y=b.mean(1)
    ca=np.average(x,weights=w,axis=0);cb=np.average(y,weights=w,axis=0)
    tangent=a-ca
    d=np.cross(tangent[:,0],tangent[:,1])[:,2]
    assert abs(d.sum())>1.e-15,abs(d.sum())
    ma=ca+(2/3)*np.average(x-ca,axis=0,weights=d)
    mb=cb+(2/3)*np.average(y-cb,axis=0,weights=d)
    au=a.reshape(-1,3)-ca;bu=b.reshape(-1,3)-cb
    Wa=au*np.repeat(w,2)[:,None]
    u,_,vt=np.linalg.svd(Wa.T@bu)
    rot=vt.T@np.diag([1.,1.,np.linalg.det(vt.T@u.T)])@u.T
    procrustes=norm(au@rot.T-bu)
    return dict(center=ma,centroid=ca,placed=mb,perimeter_center=cb,
        perimeter=float(w.sum()),perimeter_after=float(norm(b[:,1]-b[:,0]).sum()),
        area=abs(d.sum())/2,rotation=rot,rms=np.sqrt(np.average(procrustes**2,weights=np.repeat(w,2))),
        ring_spread_max=float(procrustes.max()))
def cut(a,b,f,material,levels):
    fz=material[f]
    low=fz.min(1);high=fz.max(1)
    out=[]
    for level in levels:
        t=f[(low<level)&(high>=level)]
        h=material[t]
        i=np.where((h<level)&(np.roll(h,-1,axis=1)>=level))[1]
        k=np.where((h>=level)&(np.roll(h,-1,axis=1)<level))[1]
        assert len(t)==len(i)==len(k) and len(t)>0
        order=np.arange(len(t))
        def pair(u):
            v=(u+1)%3
            ia=t[order,u];ib=t[order,v]
            factor=((level-material[ia])/(material[ib]-material[ia]))[:,None]
            return [q[ia]+factor*(q[ib]-q[ia]) for q in (a,b)]
        aa,ab=pair(i);ba,bb=pair(k)
        out.append(polygon_measure(np.stack([aa,ba],axis=1),np.stack([ab,bb],axis=1)))
    return out
def vol(a,f,z,at=.4):
    # Integrate ∫(Z - Zroot)n_z dA over the portion below the unchanged cap.
    # Face orientation is preserved by Sutherland–Hodgman clipping of boundary faces.
    plane=M[2,2]*at+M[2,3]
    u=z[f]<at;allin=u.all(1);between=(u.any(1)&~allin)
    t=a[f[allin]]
    def integral(t):
        n=np.cross(t[:,1]-t[:,0],t[:,2]-t[:,0])[:,2]
        return np.sum(n*(t[:,:,2].mean(1)-plane))/2
    s=integral(t);partial=[]
    for face in f[between]:
        p=[]
        for i,j in zip(np.roll(face,1),face):
            if (z[i]<at)!=(z[j]<at):p.append(a[i]+(at-z[i])/(z[j]-z[i])*(a[j]-a[i]))
            if z[j]<at:p.append(a[j])
        for k in range(2,len(p)):partial.append((p[0],p[k-1],p[k]))
    return float(s+integral(np.array(partial)))
def edge(a,b,f):
    pairs=np.concatenate([f[:,[0,1]],f[:,[1,2]],f[:,[2,0]]])
    edges=np.unique(np.sort(pairs,axis=1),axis=0)
    d=norm(np.diff(a[edges],axis=1)[:,0]);u=norm(np.diff(b[edges],axis=1)[:,0])
    ratio=u[d>1.e-10]/d[d>1.e-10]
    return dict(unique_edges=int(len(edges)),edge_ratio_p0_1_5_50_95_99_100=np.percentile(ratio,[0,1,5,50,95,99,100]).tolist(),
                edge_ratio_p95_abs=float(np.percentile(np.abs(ratio-1),95)))
def arc(P):
    return float(norm(np.diff(P,axis=0)).sum())
def twist(rots,c):
    D=rots[1:]@np.transpose(rots[:-1],(0,2,1))
    spin=np.stack([D[:,2,1]-D[:,1,2],D[:,0,2]-D[:,2,0],D[:,1,0]-D[:,0,1]],axis=1)/2
    theta=np.arctan2(norm(spin),(np.trace(D,axis1=1,axis2=2)-1)/2)
    k=unit(np.diff(c,axis=0))
    projected=np.einsum('ij,ij->i',unit(spin),k)
    return np.degrees(theta*projected),np.degrees(theta)
def quantify(a,b,f,z,cloth,clothids,side):
    stats=edge(a,b,f)
    t0=a[z.argmin()];t1=b[z.argmin()]
    stats.update(source_tip=t0.tolist(),tip=t1.tolist(),lowest_tip=b[b[:,2].argmin()].tolist(),
      tip_below_chin_H=float((CHIN-t1[2])/H),tip_horizontal_shift_BU=float(t1[1]-t0[1]),
      tip_to_clasp_z=float(t1[2]-.8428),tip_x_change_BU=float(t1[0]-t0[0]),
      tip_z_change_BU=float(t1[2]-t0[2]))
    volumes=[vol(v,f,z) for v in (a,b)]
    stats.update(volume_BU3=volumes,volume_ratio=volumes[1]/volumes[0])
    for n in [30,48,96]:
        levels=np.linspace(.398,.004,n) if n==30 else np.linspace(.399,z.min()+0.00010,n)
        sections=cut(a,b,f,z,levels)
        get=lambda k:np.array([i[k] for i in sections])
        p,q=get('center'),get('placed')
        L0=arc(p);L1=arc(q)
        lengths0=norm(np.diff(p,axis=0));lengths1=norm(np.diff(q,axis=0))
        stats[f'sections_{n}']=dict(midline_BU=[L0,L1],midline_ratio=L1/L0,
            boundary_center_ratio=arc(get('perimeter_center'))/arc(get('centroid')),
            perimeter_ratio_range=[float(r) for r in np.percentile(get('perimeter_after')/get('perimeter'),[0,100])],
            rigid_section_rms_max_BU=float(get('rms').max()),
            interval_ratio_p0_5_50_95_100=np.percentile(lengths1/lengths0,[0,5,50,95,100]).tolist())
        if n==48:
            R=get('rotation');oc=get('area')
            dtheta,dturn=twist(R,q)
            delta=np.diff(q,axis=0)
            center_drop=-delta[:,2]
            tilt=np.degrees(np.arccos(np.clip(center_drop/lengths1,-1,1)))
            bending=np.degrees(np.arccos(np.clip(np.sum(unit(delta)[:-1]*unit(delta)[1:],axis=1),-1,1)))
            stats.update(upward_intervals=int((center_drop<=0).sum()),drop_range_BU=[float(center_drop.min()),float(center_drop.max())],
                min_vertical_slope=float((center_drop/lengths1).min()),
                peak_turn_deg=float(dturn.max()),peak_axial_turn_deg=float(np.abs(dtheta).max()),accumulated_twist_deg=float(dtheta.sum()),
                peak_tangent_change_deg=float(bending.max()),typical_tangent_change_deg=float(np.median(bending)),
                max_front_shift_BU=float(np.abs(q[:,0]-p[:,0]).max()))
            # Signed contact tests per band. Each triangle is assigned once by material barycentre.
            zz=z[f].mean(1); bins=np.searchsorted(-.5*(levels[:-1]+levels[1:]),-zz)
            sort=np.argsort(bins);parts=np.split(sort,np.cumsum(np.bincount(bins))[:-1])
            records=[]
            for i,k in enumerate(parts):
                hh=Mesh(b,f[k])
                hits,dist,ii,u,v=hh.closest(cloth)
                mat=CLOTH[clothids[ii]]
                d=unit(u-v)
                records.append(dict(side=side,index=i,d02_z=float(levels[i]),source_area_BU2=float(oc[i]),
                    source_arc_BU=arc(p[:i+1]),arc_BU=arc(q[:i+1]),
                    **dict(zip(('x0','y0','z0','x','y','z'),[float(x) for x in np.r_[p[i],q[i]]])),
                    section_perimeter_ratio=float(get('perimeter_after')[i]/get('perimeter')[i]),
                    segment_ratio=float(lengths1[i-1]/lengths0[i-1]) if i else 1.,
                    tilt_to_down_deg=float(tilt[i-1]) if i else 0.,
                    local_twist_deg=float(dtheta[i-1]) if i else 0.,
                    section_rms_BU=float(sections[i]['rms']),closest=mat,
                    distance_BU=dist,tri_hits=hits,
                    **dict(zip(('hair_px','hair_py','hair_pz','cloth_px','cloth_py','cloth_pz','normal_x','normal_y','normal_z'),[float(x) for x in np.r_[u,v,d]]))))
            closest=min(records,key=lambda i:i['distance_BU'])
            stats.update(nearest=closest,contact_pairs=sum(i['tri_hits']for i in records),
               less_than_0005_BU=[i['index'] for i in records if i['distance_BU']<.0005],
               less_than_001_BU=[i['index'] for i in records if i['distance_BU']<.001],
               min_by_nearest_group_BU={k:min(i['distance_BU'] for i in records if i['closest']==k) for k in sorted({i['closest'] for i in records})})
    return stats,records
def run(patch,out):
    cloth,clothids=garments()
    res=dict(patch_sha256=sha(patch),matrix=M.tolist(),H=H,chin=CHIN,units='BU',sides={})
    rows=[]
    for side,a,b,f,z,meta in mesh_source(patch):
        q,records=quantify(a,b,f,z,cloth,clothids,side)
        res['sides'][side]=meta|q
        print(side,'arc/alt/vol/edge95,max twist/drop',*[round(v,6) for v in [q['sections_96']['midline_ratio'],q['sections_30']['boundary_center_ratio'],q['volume_ratio'],q['edge_ratio_p95_abs'],q['peak_axial_turn_deg'],q['min_vertical_slope']]],'near',q['nearest']['closest'],round(q['nearest']['distance_BU'],7),'hits',q['contact_pairs'],flush=True)
        rows.extend(records)
    (Q/(out+'.json')).write_text(json.dumps(res,indent=2,ensure_ascii=False)+'\n')
    with (Q/(out+'.csv')).open('w',newline='') as f:
        csvout=csv.DictWriter(f,fieldnames=list(rows[0]));csvout.writeheader();csvout.writerows(rows)
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('patch',type=Path,default=Q.parent/'locks'/'patch.npz',nargs='?')
    parser.add_argument('--name',default='audit')
    cfg=parser.parse_args()
    run(cfg.patch,cfg.name)
