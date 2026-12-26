"""F01 digits. Displace the registered E02 surface in its existing topology.
Local coordinates use 1e-3 BU, +x toward toes, +y outward, z=0 on the support plane.
Run from project root via Megumin_Live_Playground/.venv_qwen/bin/python -B.
"""
import sys
from pathlib import Path
import numpy as np
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.dont_write_bytecode=True
sys.path.append(str(ROOT/'src'))
from geometry import base, W, local, ease, unit, smooth, section, adjacency, cKDTree, relax, norms, source
from fit import curve, toes
from scipy.interpolate import CubicSpline

def spline(x,xp,yp):
    return CubicSpline(xp,yp,bc_type='natural')(np.clip(x,min(xp),max(xp)))

def bands(x):
    # Boundaries shared by adjacent digits. The tuft widens subtly before its rounded end.
    st = [74,78,82,86,90,94,97,101.8]
    return [spline(x,st,p) for p in [
        [-19.7,-19.45,-19.34,-19.05,-19.25,-19.42,-19.11,-18.43],
        [-9.72,-9.2,-8.65,-8.06,-7.14,-6.51,-6.21,-5.99],
        [.0,.23,.43,.67,1.16,1.65,1.86,2.09],
        [7.78,7.9,8.19,8.56,8.95,9.22,9.28,9.24],
        [14.44,14.92,15.34,15.59,15.87,15.68,15.65,15.5],
        [21.33,21.48,21.38,21.11,20.94,20.7,20.6,20.5]]]

# X from toe joint over the tuft, upper and lower contours before rounding the end cap.
PLANS=[
    ([81,84,87,90,93,95,97,98.5,99.7,101.2],
     [15.01,14.24,13.72,12.84,11.55,10.95,9.84,9.61,9.47,9.34],
     [1.44,1.32,.54,.025,0,.04,.52,1.51,2.47,3.33]),
    ([83,86,89,92,94,96,98,100,101.6],
     [14.6,13.64,12.12,10.43,9.05,7.82,7.11,6.84,6.79],
     [3.07,2.92,1.74,.63,.085,.038,.92,2.46,3.41]),
    ([81,84,87,90,92,94,96,98,99.1],
     [13.1,12.53,11.51,9.85,8.44,7.28,6.90,6.73,6.77],
     [3.78,3.27,1.89,.71,.31,.21,.46,1.07,1.52]),
    ([77,80,83,86,88,90,92,94.1],
     [11.9,11.34,10.19,8.68,7.85,7.15,6.93,6.88],
     [2.63,2.16,1.63,.92,.68,.64,.95,1.40]),
    ([72,75,78,80,82,84,86.8],
     [11.3,10.41,9.10,8.38,7.67,7.21,6.88],
     [2.33,1.95,1.58,1.39,1.31,1.49,2.02])]
TIPS=[101.21,101.44,98.94,93.93,86.61]
BEGIN=[84.95,85.58,85.26,81.64,77.59]
def remap(j,v,ids,f,soft=False):
    """Resection the registered rays normal to X. Fit smooth angular and axial envelopes."""
    p=v[ids]; x,y,z=p.T; start=BEGIN[j]; tip=x.max()
    st=np.linspace(start,tip-.001,940)
    sec=section(v,f,st,0)[:,[1,4,2,5]]
    assert np.isfinite(sec).all()
    yl,yh,zl,zh=[np.interp(x,st,k) for k in smooth(sec,1.8).T]
    cy=.5*(yl+yh);cz=.5*(zl+zh)
    ty=(y-cy)/np.maximum((yh-yl)*.5,.01)
    tz=(z-cz)/np.maximum((zh-zl)*.5,.01)
    # A continuous radius instead of separate axis power laws avoids cusps at the pad edges.
    power=2.15+ease(x,start,start+6)*(.53+.40*ease(-tz,0,.8))
    norm=np.maximum((abs(ty)**power+abs(tz)**power)**(1/power),1e-4)
    ty/=norm;tz/=norm
    end=[101.38,100.52,98.79,93.7,86.51][j] if soft else TIPS[j]
    tx=x+(end-tip)*ease(x,start,tip-2)
    st,high,low=PLANS[j]
    if soft:
        if j==0:high=[15.01,14.24,13.72,12.78,11.52,10.77,10.06,9.58,9.29,8.97]
        if j==1:
            low=[3.07,2.92,1.74,.63,.085,.038,.76,1.86,2.48]
            high=[14.6,13.64,12.12,10.43,8.93,7.59,6.83,6.38,6.22]
        if j==2:high=[13.1,12.53,11.51,9.85,8.39,7.27,6.69,6.14,6.05]
        if j==3:high=[11.9,11.34,10.19,8.68,7.81,7.04,6.43,6.12]
        if j==4:high=[11.3,10.41,9.10,8.38,7.63,6.81,6.22]
    top=curve(tx,st,high);sole=curve(tx,st,low)
    bounds=bands(tx)
    gap=.095+.135*(1-ease(tx,start,start+5))
    lo=bounds[j]+(gap if j else 0)
    hi=bounds[j+1]-(gap if j!=4 else 0)
    d=end-tx
    def cap(radius,power):
        return np.maximum(0,1-(1-np.clip(d/radius,0,1))**power)**.5
    ry=cap([5.21,3.94,3.70,3.33,3.05][j],2.18) if soft else cap([4.33,3.37,3.12,2.90,2.58][j],2.36)
    rz=cap([2.2,3.36,3.31,2.87,2.47][j],2.17) if soft else cap([1.88,3.4,3.31,2.87,2.47][j],2.15)
    yy=(lo+hi)*.5+(hi-lo)*.5*ty*ry
    zz=(top+sole)*.5+(top-sole)*.5*tz*rz
    blend=ease(x,start-.58,start+[4.6,3.7,3.56,3.45,2.72][j])
    return (np.stack([tx,yy,zz],1)-p)*blend[:,None]

def smooth_base(p,A):
    x,y,z=p.T.copy()
    # Extend the longitudinal tangents over the transverse seam at the base of the digits.
    edge=spline(y,[-20,-15,-10,-5,0,5,9,13,17,21],[80,82.5,83.8,84,83.7,82,80,77,74,72])
    gate=ease(x,63,74)*(1-ease(z,20,30))
    web=gate*np.exp(-((x-edge)/3.7)**2)
    b=p.copy()
    for k in range(38):
        w=web*(.38+.33*ease(z,7,11))
        b+=w[:,None]*(A@b-b)
    # The original image has a gently raised toe root and no abrupt transverse crease.
    target=spline(x,[63,68,73,77,81,85,89,93],[24.0,21.43,18.9,16.98,15.38,14.39,13.23,11.91])
    mid=np.exp(-((y+11.9)/6.8)**2)
    lift=(.47+.34*mid)*gate*(1-ease(x,80,88))*ease(z,6,13)
    b[:,2]+=lift
    b[:,2]+=np.clip(target-b[:,2],-1.8,2.5)*np.exp(-((x-82.3)/5.2)**2)*mid*ease(z,9.7,12.7)*.61
    # Leave the fifth pad slightly higher than the fourth and round its outer shell.
    b[:,1]+=.66*ease(y,15,20.4)*ease(x,61,74)*(1-ease(x,80,85))*ease(z,2.0,6.0)*(1-ease(z,12,21))
    b[:,2]+=1.39*ease(y,13,18.1)*ease(x,62,76)*(1-ease(x,78.4,83))*(1-ease(z,1.7,7.5))
    b[:,2]+=.63*ease(y,7.6,12.8)*(1-ease(y,14,18.1))*ease(x,68,78)*(1-ease(x,84,90))*(1-ease(z,.5,3.5))
    b[:,2]-=.40*ease(x,75,81)*(1-ease(x,84,89))*(1-ease(y,-9,0))*(1-ease(z,2,5))
    return b

def ease_webs(v,A):
    """Bring the roots toward their common rays. Keep a round gap under the web."""
    x,y,z=v.T.copy()
    delta=np.zeros_like(v)
    for j,(a,amp) in enumerate([(85.7,.69),(85.9,.72),(82.1,.56),(78.15,.58)]):
        u=y-bands(x)[j+1]
        back=ease(x,a-3.55,a-.45)
        radius=np.exp(-((x-a)/2.8)**2-(u/2.64)**2)
        delta[:,1]-=u*radius*back*amp
        delta[:,2]+=.68*radius*ease(z,5.5,10.4)
    # Fill the lateral metatarsal corner, carry the transition along the ray, lower the outer pad.
    delta[:,2]+=.98*np.exp(-((x-76.3)/4.4)**2-((y-17.35)/3.63)**2)*ease(z,4.7,8.8)
    delta[:,1]+=.43*np.exp(-((x-74.1)/3.65)**2)*ease(y,15,20)
    delta[:,2]-=.27*ease(y,13.5,17.8)*ease(x,73,79)*(1-ease(z,1.5,6.2))
    delta[:,2]-=.09*ease(y,8.5,10.8)*(1-ease(y,13,16))*ease(x,78,86)*(1-ease(z,1.25,4.2))
    # Put back the missing volume on the medial side of the first joint.
    delta[:,1]-=.57*np.exp(-((x-81.1)/5.0)**2)*ease(-y,12,18.5)
    delta[:,2]+=.79*np.exp(-((x-79.78)/3.85)**2-((y+17.4)/3.72)**2)*ease(z,5,11)
    delta[:,2]+=.54*np.exp(-((x-84.24)/3.75)**2-((y-2.5)/7.7)**2)*ease(z,7,11)
    b=v+relax(delta,A,2)*ease(x,64,69)[:,None]
    # Fair the original root/top transition across 12–18 longitudinal rings.
    w=ease(x,64,75)*(1-ease(x,86,99))*(.09+.38*ease(z,6,11))
    for k in range(24):
        b+=w[:,None]*(A@b-b)
        b-=.78*w[:,None]*(A@b-b)
    return b

def refine(v,g,A,soft=False):
    b=smooth_base(v,A); offset=np.zeros_like(b)
    for j,ids in enumerate(toes(g)):
        sub=g['f'][(g['parent']>=648+92*j)&(g['parent']<740+92*j)]
        offset[ids]+=remap(j,b,ids,sub,soft)
    b+=relax(offset,A,2)
    x,y,z=v.T
    # Two-pass Laplacian relaxation on the original quad rings.
    weight=ease(x,63,76)*(1-ease(z,20,30))
    # Relax again after axial fitting.
    for k in range(10):
        b+=(.36*weight)[:,None]*(A@b-b)
        b-=.285*weight[:,None]*(A@b-b)
    x,y,z=b.T.copy()
    # Blend the five adjacent knuckles along the instep tangent. Lift the hallux base gently.
    b[:,2]+=.92*np.exp(-((x-84.25)/4.4)**2-((y+12.5)/6.7)**2)*ease(z,7,12)
    b[:,2]+=.66*np.exp(-((x-79)/3.65)**2-((y-12.3)/4.4)**2)*ease(z,5,9)
    b[:,2]-=.98*np.exp(-((x-82.3)/4.4)**2-((y+14.7)/6.6)**2)*(1-ease(z,2,6))*ease(z,0,1.1)
    if soft:b=ease_webs(b,A)
    b[:,2]=np.where((x>65)&(b[:,2]<.12),np.maximum(0,b[:,2]+.004)**2/.128,b[:,2])
    return b

def nails(v,g,soft=False,silk=False):
    """Mild raised nail bed on the continuous skin. Values are plate, perimeter and edge."""
    n=norms(v,g['f'])
    field=np.zeros_like(v);res=v.copy();uvw=np.full_like(v,5.);uvw[:,2]=0.
    for j,ids in enumerate(toes(g)):
        x,y,z=v[ids].T
        width=[4.05,2.38,2.17,1.99,1.64][j]
        cy=[-12.47,-1.99,5.54,12.45,18.23][j]
        if silk:
            width=[3.75,2.28,2.08,1.87,1.55][j]
            cy=[-12.31,-1.99,5.54,12.45,18.41][j]
        dx=x.max()-x
        h=(y-cy+dx*[.042,.024,.024,.05,.061][j])/width
        z0=[8.14,4.78,4.73,4.75,4.83][j]
        depth=[1.31,1.23,1.23,1.21,1.13][j]
        s=[.32,.51,.54,.54,.61][j]
        # Tilted tangent projection across the smooth dome. Slightly arched free edge.
        u=(z-z0+s*(dx-[.90,.31,.31,.31,.28][j])+
            [.83,.27,.26,.30,.35][j]*h*h)/depth
        if soft:
            length=[5.87,3.73,3.38,3.18,2.72][j]
            zroot=[10.65,6.96,6.73,6.92,6.98][j]
            zedge=[7.22,4.20,3.99,4.10,4.10][j]
            scale=[.82,.69,.72,.72,.77][j]
            if silk:
                length=[5.13,3.58,3.16,2.96,2.6][j]
                zroot=[9.89,6.69,6.46,6.41,6.52][j]
                zedge=[7.02,3.93,3.72,3.79,3.80][j]
            edge=zedge+scale*.16
            base_z=zroot+scale*length
            u=(2*(z+scale*dx+[1.32,.43,.43,.45,.47][j]*h*h)-(base_z+edge))/(base_z-edge)
        r=(np.abs(h)**2.71+np.abs(u)**2.71)**(1./2.71)
        gate=ease(n[ids,0]+.6*n[ids,2],.08,.40)*ease(z,1.99,3.)*(1-ease(dx,4.3,7.1))
        if soft:
            gate=ease(n[ids,2],-.29,-.03)*ease(z,2.15,3.2)*(1-ease(dx,length+1.,length+2.45))
        plate=(1-ease(r,.73,1.16))*gate
        rim=np.exp(-((r-1.046)/.234)**2)*gate
        lip=np.exp(-((u+.69)/.26)**2)*plate
        uvw[ids]=np.stack([h,u,gate],1)
        field[ids]=np.c_[plate,rim*.88,lip*.51]
        res[ids]+=n[ids]*(.052*plate-.014*rim+.006*lip)[:,None]
    return res,field,uvw

def run(soft=False):
    g=base[0]; fit=np.load(W/'fitL.npz'); orig=local(g['v']); v=local(fit['v'])
    A=adjacency(v,g['q'])
    b=refine(v,g,A,soft); b,field,uvw=nails(b,g,soft)
    prefix='soft' if soft else 'toe'
    r=local(base[1]['v'],-1); d,link=cKDTree(orig).query(r)
    assert d[r[:,2]<50].max()<1e-4
    for j,s in enumerate('LR'):
        old=np.load(W/f'fit{s}.npz')['v']; sg=1-2*j
        corr=np.arange(len(v)) if j==0 else link
        pts=old.astype(float)+(b-v)[corr]*[.001,sg*.001,.001]
        pts=pts.astype('f');delta=pts-old
        assert not np.any(delta[old[:,0]<.06])
        np.savez_compressed(HERE/f'{prefix}{s}.npz',v=pts,delta=delta,nail=field[corr].astype('f'),uvw=uvw[corr].astype('f'))

if __name__=='__main__':run('--soft' in sys.argv)
