"""Depth-tested orthographic samples of the existing F01 interpolated parameter field.
No images are generated. Units in local calculations are 0.001 BU.
"""
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
F01 = HERE.parents[2]
P = 2.71

def ease(t,lo,hi):
    a = np.clip((t-lo)/(hi-lo),0,1)
    return a*a*(3.-2.*a)

def radius(h,u):
    return (abs(h)**P+abs(u)**P)**(1/P)

def read(side):
    with np.load(F01/'work'/f'reopen{side}.npz',allow_pickle=False) as f:
        return {k:f[k] for k in ('v','nail','uvw','f','parent')}

def local(d,side):
    pts = d['v'].astype(float)*1e3
    pts[:,1] = pts[:,1]-66.7 if side=='L' else -pts[:,1]-67.4
    pts[:,2] -= 18.
    return pts

def project(pts,k):
    x,y,z = pts.T
    if k=='front':
        a=np.deg2rad(1.25)
        right,up,depth=y, z*np.cos(a)-(x-95.)*np.sin(a), x*np.cos(a)+z*np.sin(a)
        box=(-19.,-7.,4.,12.)
    if k=='inner':
        right,up,depth=x,z,-y
        box=(92.,102.,4.,12.)
    if k=='top':
        vec=np.array([1.,.08,1.85])
        vec/=np.linalg.norm(vec)
        r=np.cross([0.,0.,1.],vec);r/=np.linalg.norm(r)
        t=pts-[98.,-12.,8.]
        right,up,depth=t@r,t@np.cross(vec,r),t@vec
        box=(-7.,6.,-5.,8.)
    return np.stack([right,up,depth],axis=1),box

def raster(d,side,k,zoom=32):
    # Depth buffer over the big toe ROI. All faces of the local segment are eligible.
    pts, (x0,x1,y0,y1) = project(local(d,side),k)
    nx,ny=int((x1-x0)*zoom),int((y1-y0)*zoom)
    xyh=pts[d['f']]
    ok=((xyh[:,:,:2].max(1)>[x0,y0]) & (xyh[:,:,:2].min(1)<[x1,y1])).all(1)
    face=np.full((ny,nx),-1,int)
    wt=np.zeros((ny,nx,3))
    h=np.full((ny,nx),-np.inf)
    for i in np.flatnonzero(ok):
        t=xyh[i]-[x0,y0,0.]
        x,y,z=t.T
        a,b,c = x*zoom-.5
        p,q,r = y*zoom-.5
        det=(b-a)*(r-p)-(q-p)*(c-a)
        if abs(det)<1e-12:continue
        ii,jj=np.ogrid[max(0,int(min(p,q,r))):min(ny,int(max(p,q,r))+1),max(0,int(min(a,b,c))):min(nx,int(max(a,b,c))+1)]
        v=((jj-a)*(r-p)-(ii-p)*(c-a))/det
        w=((ii-p)*(b-a)-(jj-a)*(q-p))/det
        u=1.-v-w
        ztest=u*z[0]+v*z[1]+w*z[2]
        m=(u>=-1e-10)&(v>=-1e-10)&(w>=-1e-10)&(ztest>h[ii,jj])
        if m.any():
            at,bt=np.nonzero(m)
            row,col=ii[at,0],jj[0,bt]
            h[row,col]=ztest[m]
            face[row,col]=i
            wt[row,col]=np.stack([u[m],v[m],w[m]],1)
    # Exclude second toe even where that toe is visible behind the first.
    good=(face>=0)&((d['parent'][face]-648)//92==0)
    row,col=np.nonzero(good)
    return dict(ids=d['f'][face[good]],wt=wt[good],x=(col+.5)/zoom+x0,y=(row+.5)/zoom+y0,
                row=row,col=col,shape=(ny,nx),zoom=zoom,view=k)

def params(g,uvw):
    h,u,gate=np.einsum('ij,ijk->ki',g['wt'],uvw[g['ids']])
    return radius(h,u),gate,u

def summarize(g,uvw):
    n=g['zoom']
    r,gate,u=params(g,uvw)
    m=(r<=.992)&(gate>.5)
    x,y=g['x'][m],g['y'][m]
    rows=np.bincount(g['col'][m],minlength=g['shape'][1])
    profile=rows.reshape(-1,n//2).mean(1)/(n/4)
    edge=(r>0.91)&(r<1.08)
    # F01-matched views have four reference pixels per .001 BU.
    out=dict(xlim=[x.min(),x.max()],ylim=[y.min(),y.max()],width_px=np.ptp(x)*4+4/n,
             height_px=np.ptp(y)*4+4/n,area_px2=len(x)*(4/n)**2,
             wide_px=(rows>=n/2).sum()*4/n,peak_px=rows.max()*4/n,
             gate_min=gate[edge].min(),profile_2px=profile.tolist())
    assert x.size and min(g["row"][m])>0 and max(g["row"][m])<g["shape"][0]-1
    assert min(g["col"][m])>0 and max(g["col"][m])<g["shape"][1]-1
    return out

def hit(tri,x,y):
    """Return frontmost depth on the actual triangulation in an orthographic view."""
    a,b,c=tri.transpose(1,0,2)
    b=b-a
    c=c-a
    px=x-a[:,0]
    py=y-a[:,1]
    det=b[:,0]*c[:,1]-c[:,0]*b[:,1]
    ok=np.flatnonzero(abs(det)>1.e-12)
    u=(px[ok]*c[ok,1]-py[ok]*c[ok,0])/det[ok]
    v=(py[ok]*b[ok,0]-px[ok]*b[ok,1])/det[ok]
    valid=(u>=-1.e-9)&(v>=-1.e-9)&(u+v<=1.+1.e-9)
    ids=ok[valid]
    depths=a[ids,2]+u[valid]*b[ids,2]+v[valid]*c[ids,2]
    return float(depths.max())

def trace(d,xy):
    """Check where a set of left inner-panel drawing samples fall in the front panel."""
    pts=local(d,'L')
    inner=project(pts,'inner')[0][d['f']]
    front=project(pts,'front')[0][d['f']]
    lines=[]
    for i,j in xy:
        # Given integer column and row, shoot through their actual centers.
        x=(i+.5-96.5)/4
        z=(794.5-j-.5)/4
        y=-hit(inner,x,z)
        u,v,depth=project(np.array([[x,y,z]]),'front')[0][0]
        discrepancy=abs(hit(front,u,v)-depth)*.001
        lines.append(dict(inner_col_row=[i,j],front_xy_from_panel_corner=[278.5+4*u,799.5-4*v],
                          front_depth_residual_BU=discrepancy,visible=bool(discrepancy<1e-8)))
    return lines
