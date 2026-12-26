"""Fit a smooth shared axillary field using DQ-deformed edges from body and shirt."""
import numpy as np
from scipy.sparse import csr_matrix, vstack
from scipy.optimize import minimize
from scipy.ndimage import laplace
from lab import *
from shoulder import _ease as e

def basis(p,step=6.,bounds=(29.,766.),shape=(19,24)):
    # Tensor product cubic B-spline with zero extension and a smooth local window.
    v=np.c_[np.abs(p[:,1]),p[:,2]]*1000
    z=(v-bounds)/step
    c=np.floor(z).astype(int)
    k=z-c
    def terms(u):
        return np.column_stack(((1-u)**3,4-6*u*u+3*u**3,1+3*u+3*u*u-3*u**3,u**3))/6
    m,n=shape
    a,b=(terms(u) for u in k.T)
    y,t=v.T
    mask=e((y-32)/27)*e((126-y)/27)*e((t-777)/29)*e((899-t)/27)
    w=a[:,:,None]*b[:,None,:]*mask[:,None,None]
    iy,iz=(u[:,None]+np.arange(-1,3) for u in c.T)
    ids=iy[:,:,None]*n+iz[:,None,:]
    keep=((iy>=0)&(iy<m))[:,:,None]&((iz>=0)&(iz<n))[:,None,:]&(w>0)
    j=np.where(keep)
    M=csr_matrix((w[j],(j[0],ids[j])),shape=(len(p),m*n))
    return M

def get_data():
    sets=surface('L')
    v=np.concatenate([k['v'] for k in sets])
    f=np.concatenate([sets[0]['f'],len(sets[0]['v'])+sets[1]['f']])
    M=basis(v)
    edges=np.unique(np.sort(np.stack([f.ravel(),f[:,[1,2,0]].ravel()],1),1),axis=0)
    sel=(np.diff(M.indptr)>0)[edges].any(1)
    edges=edges[sel]
    ids,ee=np.unique(edges,return_inverse=True)
    return v[ids],ee.reshape(-1,2),M[ids]

def polynomials(v,transforms):
    w=shoulder.analytic(v,'L')
    X,Y,Z=v.T
    y=np.abs(Y)*1000; z=Z*1000
    band=e((y-21)/54.)*e((z-799)/82.)
    blade=.58*e((.046-X)/.036)*e((.919-Z)/.045)
    chest=np.stack([1-band,band*(1-blade),band*blade,y*0],axis=1)
    arm=np.zeros_like(chest)
    arm[:,-1]=1.
    pv=np.c_[v,np.zeros(len(v))]
    q,t=transforms
    qd=.5*qmul(np.column_stack([t,np.zeros(len(t))]),q)
    coeff=[]
    for z in [chest,arm,.5*(arm+chest)]:
        a=z@q;b=z@qd
        raw=qmul(qmul(a,pv)+2*b,a*[-1,-1,-1,1])
        coeff.append(np.c_[raw[:,:3]*1000,(a*a).sum(1)])
    C,D,E=coeff
    A=2*(C+D-2*E)
    B=D-C-A
    return A,B,C

def fit(steps=130):
    v,edges,M=get_data()
    print(len(v),len(edges),M.shape,flush=True)
    w=shoulder.analytic(v,'L')['upper_arm.L']
    a,b=edges.T
    Linv=1./(1e6*np.square(v[a]-v[b]).sum(1))
    tasks=[('side',155),('front',155),('front',90),('side',8)]
    A,B,C=(np.array(t) for t in zip(*(polynomials(v,pose('L',*f)) for f in tasks)))
    coef=np.array([1.,1.,3.,4.])[:,None]
    n=len(w)
    y,z=np.abs(v[:,1])*1000,v[:,2]*1000
    conf=2.+260*e((58-y)/14.) + 250*e((824-z)/25.)*e((85-y)/10.)+150*e((807-z)/21.)*e((y-87.)/13.)
    def loss(g):
        off=M@g
        dw=.25+0.*w
        raw=w + dw*off
        front=np.clip(raw,0,1)
        r=front[None,:,None]
        num=(A*r+B)*r+C
        dnum=2*A*r+B
        den=num[:,:,3:]
        q=num[:,:,:3]/den
        dq=(dnum[:,:,:3]-q*dnum[:,:,3:])/den
        length=q[:,a]-q[:,b]
        ratio=(length*length).sum(2)*Linv
        # High p powers weight narrow zones. Preserve compressive folds by a barrier.
        P=ratio/8
        l=(P**5+.00001/np.maximum(ratio,.0001)**2)*coef
        dl=(.625*P**4-.00002/np.maximum(ratio,.0001)**3)*coef
        x=length*(2*Linv*dl)[:,:,None]
        grad=np.bincount(a,(x*dq[:,a]).sum((0,2)),minlength=n)-np.bincount(b,(x*dq[:,b]).sum((0,2)),minlength=n)
        reg=.08*np.sum(g*g)+np.sum(conf*(raw-w)**2)+280*np.sum((front-raw)**2)
        grad=(grad*(raw==front)+2*conf*(raw-w)+560*(raw-front))*dw
        return float(l.sum()+reg),M.T@grad+.16*g
    init=np.zeros(M.shape[1])
    print('before',loss(init)[0],flush=True)
    ret=minimize(loss,init,method='L-BFGS-B',jac=True,bounds=[(-2.,2.)]*len(init),options=dict(maxiter=steps,maxcor=12))
    print(ret.fun,ret.message,flush=True)
    np.save(HERE/'band.npy',ret.x.reshape(19,24))
    return ret.x

def correction(p,s):
    w=shoulder.analytic(p,s)['upper_arm.'+s]
    off=basis(p)@np.load(HERE/'band.npy').ravel()
    v=np.clip(w+.25*off,0,1)
    x,y,z=p.T
    band=e((np.abs(y)*1000-21)/54.)*e((z*1000-799)/82.)
    return shoulder._split(p,s,v,band)

if __name__=='__main__':
    from explore import report
    fit()
    report(correction)
