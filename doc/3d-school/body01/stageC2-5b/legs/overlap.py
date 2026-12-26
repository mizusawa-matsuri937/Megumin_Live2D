"""Inspect rays at the C01 center pleat opening using the unedited surface."""
import numpy as np
AZ=(0,-15,-20,-25,-30,-32,-35,-40,-45,-50,-55,-60,-65,15,30,45,60)
HEIGHTS=np.arange(541,581)/1000

def ray_test(data,cloth,fold=None):
    ids,v,t,c,p=(data[k] for k in 'ids v t c p'.split())
    # Narrow volume in front of the back lining, extending beyond the pleat on both sides.
    subset=(p[:,0]>.037)&(p[:,2]>.531)&(p[:,2]<.598)&(abs(p[:,1])<.085)
    idx=np.flatnonzero(subset)
    tris=v[t[idx]].astype(float)
    row=np.full(5173784,-1,'i')
    row[cloth['ids']]=cloth['zone']
    values=row[ids[idx]]
    kleg=cloth['keys'].tolist().index('leg')
    if fold is not None:
        tris=np.concatenate((tris,fold['verts'][fold['faces']].astype(float)))
        values=np.r_[values,np.where(fold['zone']==1,cloth['keys'].tolist().index('hem'),cloth['keys'].tolist().index('skirt_inner'))]
    zlo=tris[:,:,2].min(1)
    zhi=tris[:,:,2].max(1)
    points=[]
    for az in AZ:
        a=np.radians(az)
        eye=np.array([np.cos(a),np.sin(a),0])
        right=np.array([-np.sin(a),np.cos(a),0])
        u=tris@right;h=tris[:,:,2];d=tris@eye
        center=-.079*np.sin(a)
        col=(u.max(1)>=center-.022)&(u.min(1)<=center+.022)
        for z in HEIGHTS:
            m=col&(zlo<=z)&(zhi>=z)
            if not m.any():continue
            q=np.flatnonzero(m)
            grid=np.linspace(center-.021,center+.021,421)
            ud=u[q];hd=h[q];dep=d[q]
            du1=(ud[:,1]-ud[:,0])[:,None];du2=(ud[:,2]-ud[:,0])[:,None]
            dh1=(hd[:,1]-hd[:,0])[:,None];dh2=(hd[:,2]-hd[:,0])[:,None]
            det=du1*dh2-du2*dh1
            valid=det>1.e-13
            g=grid[None,:]-ud[:,0,None];l=z-hd[:,0,None]
            a1=(g*dh2-l*du2)/np.where(valid,det,1.);a2=(l*du1-g*dh1)/np.where(valid,det,1.);a0=1.-a1-a2
            depth=np.where(valid&(a1>=-1.e-6)&(a2>=-1.e-6)&(a0>=-1.e-6),a0*dep[:,0,None]+a1*dep[:,1,None]+a2*dep[:,2,None],-np.inf)
            f=q[depth.argmax(axis=0)]
            mask=(values[f]==kleg)&(depth.max(axis=0)>-np.inf)
            runs=np.flatnonzero(np.diff(np.r_[False,mask,False].astype(int))).reshape(-1,2)
            for l0,r0 in runs:
                if l0==0 or r0==len(grid) or r0-l0<2: continue
                x0=idx[f[(l0+r0)//2]]
                point=dict(degrees=az,z_BU=z,grid_width_BU=round((r0-l0)*.0001,5),face=int(ids[x0]),raw_srgb_255=c[x0].tolist(),xyz_centroid_BU=p[x0].tolist(),sides=cloth['keys'][values[f[[l0-1,r0]]]].tolist())
                points.append(point)
    return points

