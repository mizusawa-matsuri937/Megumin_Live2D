"""Conservative collar separation and radial winding checks on the local neck band."""
from __future__ import annotations

import numpy as np


def collar(tri,shirt,cap=.001):
    """AABB lower bound for every local shirt triangle versus every edited face."""
    if not len(tri):
        return {'tested_edited_faces':0}
    c,d=shirt.min(1),shirt.max(1)
    keep=tri[:,:,2].min(1)<=d[:,2].max()+cap
    near=tri[keep]
    minimum=cap
    pairs=0
    if len(near):
        retained=d[:,2]>=near[:,:,2].min()-cap
        c,d=c[retained],d[retained]
        for start in range(0,len(near),128):
            t=near[start:start+128]
            a,b=t.min(1),t.max(1)
            offset=np.maximum(0,np.maximum(a[:,None,:]-d,c-b[:,None,:]))
            dist2=np.einsum('ijk,ijk->ij',offset,offset)
            minimum=min(minimum,float(np.sqrt(dist2.min())))
            pairs+=int((dist2==0).sum())
    return dict(tested_edited_faces=len(tri),shirt_triangles=len(shirt),
                z_filtered_neck_faces=len(near),cap_BU=cap,
                conservative_distance_lower_bound_BU=minimum,overlapping_box_pairs=pairs)


def radial(v,f,rim,lo=.925,hi=.951):
    """At each regular Z, all arcs are angularly monotone and one ray crosses once.

    A radial normal dot is affine across one triangle, so it suffices to bound
    it at the three vertices. The chosen +X half-line avoids input vertices.
    """
    z=v[f,2]
    axis=np.array([.04,.00001112334567])
    band=(z.min(1)<=hi)&(z.max(1)>=lo)
    t=v[f[band]]
    n=np.cross(t[:,1]-t[:,0],t[:,2]-t[:,0])
    n=n/np.maximum(np.linalg.norm(n,axis=1)[:,None],1.e-28)
    dot=np.einsum('ijk,ik->ij',t[:,:,:2]-axis,n[:,:2])
    rim_below=bool((v[rim,2]<lo).all())
    origin_clear=bool((v[:,1]!=axis[1]).all())
    # Keeping a canonical edge order avoids roundoff gaps at shared edges.
    tri=f[band]
    y=v[tri,1]-axis[1]
    tri=tri[(y.min(1)<0)&(y.max(1)>0)]
    ends=np.sort(np.column_stack((tri.ravel(),np.roll(tri,-1,axis=1).ravel())),axis=1)
    a,b=ends.T
    keep=(v[a,1]-axis[1])*(v[b,1]-axis[1])<0
    p,q=v[a[keep]],v[b[keep]]
    points=p+(q-p)*((axis[1]-p[:,1])/(q[:,1]-p[:,1]))[:,None]
    lines=points.reshape(-1,2,3)
    abscissas=lines[:,:,0]-axis[0]
    intersects_axis=bool((abscissas.prod(1)<=0).any())
    line_z=lines[abscissas.min(1)>0,:,2]
    low=np.maximum(line_z.min(1),lo)
    high=np.minimum(line_z.max(1),hi)
    good=low<high
    begin=np.sort(low[good])
    end=np.sort(high[good])
    single=bool(len(begin) and begin[0]==lo and end[-1]==hi and np.array_equal(begin[1:],end[:-1]))
    return dict(band_z_BU=[lo,hi],axis_xy_BU=axis.tolist(),tested_faces=len(t),
                radial_minimum_dot_BU=float(dot.min()),nonpositive_face_corners=int((dot<=0).sum()),
                active_ray_segments=len(begin),single_ray_coverage=single,
                no_boundary_cut_in_band=rim_below,
                angular_check_ok=bool(single and not intersects_axis and rim_below and origin_clear and dot.min()>0))
