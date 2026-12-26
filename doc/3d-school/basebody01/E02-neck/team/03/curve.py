"""Posterior cervical contour fairing from exact horizontal section samples."""
from pathlib import Path
import numpy as np
from scipy.interpolate import RectBivariateSpline
from scipy.linalg import solve
from scipy.ndimage import gaussian_filter1d

HERE=Path(__file__).resolve().parent
W=HERE.parents[1]/'work'
with np.load(W/'neck.npz') as data:
    original=data['v']
    f=data['f']
v=original.astype(float)*1000
edges=np.unique(np.sort(np.c_[f.ravel(),np.roll(f,1,axis=1).ravel()],axis=1),axis=0)
origin=np.array([42.,0.])
zs=np.arange(922.,952.001,.25)
angles=np.arange(-135.,135.01,.5)


def slices(points, levels):
    a,b=points[edges].transpose(1,0,2)
    high=np.maximum(a[:,2],b[:,2])
    low=np.minimum(a[:,2],b[:,2])
    for level in levels:
        ids=(low<level)&(level<=high)
        x=a[ids]
        d=b[ids]-x
        yield (x+d*((level-x[:,2])/d[:,2])[:,None])[:,:2]


def radii():
    rows=[]
    for xy in slices(v,zs):
        dx=xy-origin
        a=np.degrees(np.arctan2(dx[:,1],-dx[:,0]))
        rows.append(np.interp(angles,a,np.linalg.norm(dx,axis=1),period=360.))
    return gaussian_filter1d(np.array(rows),4,axis=1)


def ramp(x,lo,hi):
    t=np.clip((x-lo)/(hi-lo),0,1)
    return t**3*(10-15*t+6*t*t)


def fair(r,scale=5.5,third=2.25):
    # Minimize radial departure and integrated squared 2nd/3rd derivatives.
    # The rings bordering each end stay fixed. No change to the point order or Z.
    dz=zs[1]-zs[0]
    ident=np.eye(len(zs))
    d2=np.diff(ident,2,axis=0)*(scale/dz)**2
    d3=np.diff(ident,3,axis=0)*(third/dz)**3
    energy=d2.T@d2+d3.T@d3
    edit=(zs>925.5)&(zs<949.25)
    target=r.copy()
    target[edit]+=solve((energy+ident)[edit][:,edit],-(energy@r)[edit],assume_a='pos')
    u=v[:,:2]-origin
    z=v[:,2]
    theta=np.degrees(np.arctan2(u[:,1],-u[:,0]))
    radius=np.linalg.norm(u,axis=1)
    weight=ramp(z,925.5,927.)*ramp(949.25-z,0.,1.5)*ramp(115.-abs(theta),0.,39.)
    mask=weight>0
    wanted=RectBivariateSpline(zs,angles,target).ev(z[mask],theta[mask])
    p=original.copy()
    dr=(wanted-radius[mask])*weight[mask]
    p[mask,:2]=(v[mask,:2]+u[mask]*(dr/radius[mask])[:,None])*.001
    assert np.array_equal(p[~mask],original[~mask]) and np.array_equal(p[:,2],original[:,2])
    return p


def profile(p):
    heights=np.arange(926.,949.51,.25)
    theta=np.deg2rad(np.arange(-90,91,15))
    axes=np.column_stack([np.cos(theta),np.sin(theta)])
    s=np.array([(q@axes.T).min(0) for q in slices(p.astype(float)*1000,heights)])
    slopes=np.gradient(s,heights,axis=0)
    mid=(heights>=930)&(heights<=944)
    i=np.where(np.rad2deg(theta).round()==-30)[0][0]
    return dict(max_move=float(np.linalg.norm(p.astype(float)-original,axis=1).max()),
                r120_slope=slopes[mid,i][::4].round(4).tolist(),
                r120_min=float(slopes[mid,i].min()),
                min_75=float(slopes[mid,1:-1].min()),
                max_curvature_75=float(abs(np.diff(slopes[mid,1:-1],axis=0)/.25).max()),
                r120_curvature=float(abs(np.diff(slopes[mid,i])/.25).max()))


if __name__=='__main__':
    result=fair(radii())
    np.savez_compressed(HERE/'curve.npz',v=result)
    print('curve',profile(result))
