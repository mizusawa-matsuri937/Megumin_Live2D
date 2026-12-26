"""F01 third refinement. Fair dorsal tangent arcs, preserve web interior and support pads."""
from toe_refine import *

def dorsal_delta(v,g,A):
    # A smooth correction over the crown, driven by axial slopes measured on the fitted surface.
    x,y,z=v.T.copy(); dx=np.zeros_like(v); b=bands(x)
    def gauss(x0,r,y0,w):
        return np.exp(-((x-x0)/r)**2-((y-y0)/w)**2)
    dz=(.68*gauss(78.5,5.2,-16.2,4.3)-.34*gauss(85.32,4.5,-16.05,5.4)+.215*gauss(86.38,4.35,-12.75,4.4)
       +.35*gauss(79.4,4.65,-10.,4.2)-.17*gauss(82.8,2.8,-8.65,2.7)
       +.28*gauss(85.,2.,-2.,4.)-.34*gauss(88.0,2.35,-2.55,3.7)
       +.29*gauss(81.9,2.9,5.7,3.6)-.42*gauss(85.05,3.1,5.14,3.75)
       +.41*gauss(78.3,2.9,12.45,3.4)-.51*gauss(82.21,2.95,12.15,3.47)
       +.24*gauss(75.5,2.95,17.65,4.2))
    dx[:,2]+=dz*ease(z,5,11)*ease(x,66,72)
    # Subtle taper through the middle segments. Leave the tip pads fuller than the neck.
    for j,ids in enumerate(toes(g)):
        end=v[ids,0].max()
        d=end-x[ids]
        s=[6.25,3.8,3.5,3.28,2.96][j]
        cy=(b[j][ids]+b[j+1][ids])*.5
        n=(y[ids]-cy)/s
        fall=np.exp(-((d-[9.2,7.45,7.15,6.65,5.44][j])/[2.75,2.37,2.5,2.35,1.94][j])**2)
        fade=1-ease(d,9.65,11.7)
        dx[ids,1]-=n*fall*fade*[.058,.078,.066,.06,.062][j]
        dx[ids,2]-=fall*fade*ease(z[ids],3.6,8.3)*[.04,.19,.21,.17,.11][j]
        # Tilt the outer pad and draw the end slightly inward in X toward the outer edge.
        if j==4:
            w=1-ease(d,2.35,9.2)
            dx[ids,1]+=.20*w
            dx[ids,0]-=.37*n*w
            dx[ids,2]-=.26*n*ease(z[ids],1.1,5.7)*w
        if j==0:
            dx[ids,2]-=.53*np.exp(-((d-4.31)/2.78)**2)*ease(z[ids],5,9)
        if 1<=j<=4:
            dx[ids,2]-=.32*np.exp(-((d-2.88)/3.)**2)*ease(z[ids],.5,6.58)
    return relax(dx,A,2)*ease(x,64,70)[:,None]

def fair(v,g,A):
    # Fit a moving tangent plane to the upward-facing samples of each old patch.
    # Use short transverse falloff in Y so the crease between adjacent rays stays readable.
    x,y,z=v.T.copy(); n=norms(v,g['f'])
    axis=spline(y,[-20,-15,-10,-5,0,5,9,13,17,21],[80,82.5,83.8,84,83.7,82,80,77,74,72])
    reach=ease(x,64,75)*(1-ease(x-axis,2.35,9.05))
    pool=np.flatnonzero((n[:,2]>.21)&(x>58)&(z>4.5))
    sel=np.flatnonzero((reach>0)&(n[:,2]>.21)&(z>4.5))
    xyz=v/[3.18,1.61,3.9]
    tree=cKDTree(xyz[pool])
    d,k=tree.query(xyz[sel],k=135)
    near=pool[k]
    # Compensate nonuniform Catmull-Clark sample density by the local incident areas.
    a,b,c=v[g['f']].transpose(1,0,2)
    area=np.linalg.norm(np.cross(b-a,c-a),axis=1)
    wv=np.bincount(g['f'].ravel(),np.repeat(area,3),minlength=len(v))
    w=np.exp(-d*d)*np.clip(wv[near],.05,2.)*ease(n[near,2],.21,.71)
    xy=v[near,:2]-v[sel,None,:2]
    design=np.dstack((np.ones_like(w),xy))
    mat=design.transpose(0,2,1)*w[:,None,:]
    norm=mat@design
    coeff=np.linalg.solve(norm+1e-6*np.eye(3), mat@v[near,2,None])
    r=np.zeros_like(v)
    r[sel,2]=np.clip(coeff[:,0,0]-z[sel],-.7,.7)*ease(n[sel,2],.23,.79)*reach[sel]
    return v+relax(r,A,3)*.87

def silk(v,g,A):
    b=refine(v,g,A,True)
    b+=dorsal_delta(b,g,A)
    b=fair(b,g,A)
    # Smooth across medial and dorsal roots, tapering off well before nail beds.
    x,y,z=b.T.copy()
    edge=spline(y,[-20,-15,-10,-5,0,5,9,13,17,21],[80,82.5,83.8,84,83.7,82,80,77,74,72])
    w=.49*ease(x,64,72)*(1-ease(x-edge,1.7,7.8))*ease(z,7,11.8)
    for _ in range(18):
        b+=w[:,None]*(A@b-b)
        b-=.83*w[:,None]*(A@b-b)
    # Distribute turning in the valleys of the webs over the two incident quad bands.
    w=np.zeros_like(x)
    for x0,y0 in [(84.1,-8.73),(84.4,.56),(80.85,8.25),(76.20,14.90)]:
        w+=np.exp(-((x-x0)/2.95)**2-((y-y0)/2.20)**2)
    w*=.4*(1-ease(z,7.3,11.35))*ease(z,1.,3.)
    for _ in range(12):
        b+=w[:,None]*(A@b-b)
    # Force no movement beyond the assigned ring domain.
    b[v[:,0]<64]=v[v[:,0]<64]
    return b

def run():
    g=base[0]; fit=np.load(W/'fitL.npz'); orig=local(g['v']); v=local(fit['v'])
    A=adjacency(v,g['q'])
    b=silk(v,g,A); b,field,uvw=nails(b,g,True,silk=True)
    r=local(base[1]['v'],-1); d,link=cKDTree(orig).query(r)
    assert d[r[:,2]<50].max()<1e-4
    for j,s in enumerate('LR'):
        old=np.load(W/f'fit{s}.npz')['v']; sg=1-2*j
        corr=np.arange(len(v)) if j==0 else link
        pts=old.astype(float)+(b-v)[corr]*[.001,sg*.001,.001]
        pts=pts.astype('f');delta=pts-old
        assert not np.any(delta[old[:,0]<.064])
        np.savez_compressed(HERE/f'silk{s}.npz',v=pts,delta=delta,nail=field[corr].astype('f'),uvw=uvw[corr].astype('f'))
if __name__=='__main__':run()
