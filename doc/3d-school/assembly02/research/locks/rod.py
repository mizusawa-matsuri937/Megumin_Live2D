"""Inextensible bundle mechanics for side-lock material rings. Coordinates in 0.001 BU."""
from bend import *
import math
N=80
K=14
ZCUT=.399
GRAVITY=9.80665
PITCH_B=900.
ROLL_B=8500.
def area_centroid(q,z):
    cuts=((q[:,:,2]<z).sum(1))
    p=q[(cuts>0)&(cuts<3)]
    below=(p[:,:,2]<z)
    i,j=np.where(below!=np.roll(below,-1,axis=1))
    a=p[i,j];b=p[i,(j+1)%3]
    t=(z-a[:,2])/(b[:,2]-a[:,2])
    x=a+t[:,None]*(b-a)
    u=x[below[i,j],:2];v=x[~below[i,j],:2]
    origin=u.mean(0)
    u-=origin;v-=origin
    w=u[:,0]*v[:,1]-u[:,1]*v[:,0]
    ctr=origin+np.average(u+v,axis=0,weights=w)/3.
    return np.r_[ctr,z],abs(w.sum())/2
def basis(q,k=K):
    # Interpolating Catmull-Rom cubic with zero derivatives at the two ends.
    p=np.clip(q,0.,1.)*k;i=np.clip(np.floor(p).astype(int),0,k-1);t=(p-i)[:,None]
    vals=np.eye(k+1)[:,1:]
    tt=np.zeros_like(vals);tt[1:-1]=(vals[2:]-vals[:-2])/2.
    return vals[i]+t*t*(3.-2*t)*(vals[i+1]-vals[i])+t*(1.-t)*((1-t)*tt[i]-t*tt[i+1])
def orth(ang):
    # Pitch in the direction of +X and roll in the direction of +Y for a downward filament.
    pitch,roll=ang.T;c=np.cos(pitch);s=np.sin(pitch);u=np.cos(roll);v=np.sin(roll);z=np.zeros_like(s)
    return np.array([[c,z,-s],[-v*s,u,-v*c],[u*s,v,u*c]]).transpose(2,0,1)
def matvec(b,x):return np.einsum('nij,nj->ni',b,x)
def smooth(v):
    w=v.copy()
    for _ in range(3):w[1:-1]=(w[1:-1]+.5*(w[2:]+w[:-2]))*.5
    return w
class Bundle:
    def __init__(self,v,f,side,*,B=(PITCH_B,ROLL_B)):
        self.side=side;self.v=v;self.f=f
        self.top=top=1000*to_body(np.array([0.,0.,ZCUT]))[2]
        self.zlim=np.linspace(top,np.min(v[:,2]),N+1)
        tri=v[f];pc=[];ar=[]
        for z in self.zlim[:-1]:
            vec,w=area_centroid(tri[(tri[:,:,2].min(1)<=z)&(tri[:,:,2].max(1)>=z)],z)
            pc.append(vec);ar.append(w)
        pc.append(v[v[:,2].argmin()]);ar.append(0.)
        self.rest=rest=smooth(np.array(pc))
        self.area=area=smooth(np.asarray(ar))
        self.steps=steps=np.diff(rest,axis=0);self.ds=ds=np.linalg.norm(steps,axis=1)
        length=np.cumsum(np.r_[0.,ds]);self.arc=length
        self.mass=mass=np.r_[(area[:-1]+area[1:])/2.*(-steps[:,2])]
        self.mass=mass=mass/mass.sum()
        self.load=np.cumsum(mass[::-1])[::-1]-.5*mass
        self.bs=basis(length/length[-1])
        self.mid=basis((length[1:]+length[:-1])/(2*length[-1]))
        self.rigidity=.15+.85*((area[1:]+area[:-1])*.5/np.mean(area))**1.8
        self.B=np.asarray(B)
        db=np.diff(self.bs,axis=0)
        self.H=np.kron((db.T*(self.rigidity/ds))@db,np.diag(self.B))
        self.S=np.clip((top-v[:,2])/(top-self.zlim[-1])*N,0.,N)
        self.ii=np.minimum(self.S.astype(int),N-1)
        self.a=(self.S-self.ii)[:,None]
        self.rel=v-(self.rest[self.ii]*(1-self.a)+self.rest[self.ii+1]*self.a)
        self.free=(v[:,2]<top)
    def centre(self,q):
        e=self.mid@q.reshape(K,2)
        dp=matvec(orth(e),self.steps)
        return np.cumsum(np.vstack((self.rest[0],dp)),axis=0)
    def F(self,q):
        c=self.centre(q)
        R=orth(self.bs@q.reshape(K,2))
        return c,R
    def surface(self,q):
        c,R=self.F(q)
        i,a=self.ii,self.a
        # Linear interpolation on small rotation matrices; norm residual is checked against exact circles.
        w=(1-a)*(c[i]+matvec(R[i],self.rel))+a*(c[i+1]+matvec(R[i+1],self.rel))
        w[~self.free]=self.v[~self.free]
        return w
    def energy(self,q):
        e=self.mid@q.reshape(K,2)
        x,y,z=self.steps.T;c,s=np.cos(e[:,0]),np.sin(e[:,0]);u,v=np.cos(e[:,1]),np.sin(e[:,1])
        A=x*s+z*c;D=x*c-z*s
        U=A*u+y*v
        gravity=self.load@(U-z)
        grad=np.stack((u*D,y*u-v*A),axis=1)
        H=np.array([[-u*A,-v*D],[-v*D,-U]]).transpose(2,0,1)
        Kgrav=np.einsum('i,ij,ikl,im->jkml',self.load,self.mid,H,self.mid,optimize=True).reshape(2*K,2*K)
        g=(self.mid.T@(self.load[:,None]*grad)).ravel()
        return gravity+.5*(q@self.H@q),g+self.H@q,Kgrav+self.H
    def point_deriv(self,q,witness):
        c,R=self.F(q)
        # Locate the actual supporting triangle's section via its inverse oriented frame.
        p=np.array(witness)
        proj=np.einsum('nij,nj->ni',R.transpose(0,2,1),p-c)[:,2]
        t=np.flatnonzero((proj[1:]>=0)&(proj[:-1]<=0))
        i=int(t[0]) if len(t) else int(np.clip(np.argmin(abs(proj)),0,N-1))
        h=float(np.clip(-proj[i]/(proj[i+1]-proj[i]),0,1))
        p0=p-((1-h)*c[i]+h*c[i+1])
        relp=((1-h)*R[i]+h*R[i+1]).T@p0
        def sample(q):
            a,b=self.F(q)
            return (1-h)*(a[i]+b[i]@relp)+h*(a[i+1]+b[i+1]@relp)
        J=np.array([(sample(q+e)-sample(q-e))/2e-6 for e in np.eye(2*K)*1e-6]).T
        return J
def constrained(H,g,G,h):
    # min 1/2 dx^T H dx + g^T dx subject to G dx >= h. Projected dual Newton iteration.
    Hinv=np.linalg.inv(H)
    uncon=-Hinv@g
    if len(G)==0:return uncon,np.zeros(0)
    T=Hinv@G.T; A=G@T
    b=h-G@uncon; alpha=np.zeros(len(G)); ids=[]
    for j in range(128):
        res=b-A@alpha;i=int(np.argmax(res))
        if res[i]<1e-8:break
        if i not in ids:ids.append(i)
        else:break
        while ids:
            x=np.linalg.solve(A[np.ix_(ids,ids)]+1e-8*np.eye(len(ids)),b[ids])
            if np.all(x>=0):
                alpha[:]=0;alpha[ids]=x;break
            k=np.argmin(x);alpha[ids[k]]=0;ids.pop(k)
    return uncon+T@alpha,alpha
def room(side):
    G={}
    for i in [1,7,11,13,14,15 if side<0 else 16,17,12]:
        with np.load(WORK/('body%02d.npz'%i)) as d:
            v,f,m=d['v']*1000,d['f'],d['mat']
            if i==1:f=f[m!=22]
            mask=(v[:,1]*side>10)&(v[:,1]*side<94)&(v[:,2]>793)&(v[:,0]>7)
            v,f=compact(v,f[mask[f].any(1)])
            if len(v):G[i]=(Mesh(v,f),v,f)
    return G
def constraints(B,q,garments,gap=.30):
    X=B.surface(q)
    hair=Mesh(X,B.f)
    G=[];h=[];s={}
    for i,(mesh,v,f) in garments.items():
        r,ds=hair.xgap(mesh,per_face=True)
        if not r:continue
        d=r['x_gap_BU'];p=np.asarray(r['front_surface'])
        t=v[f[np.argmin(ds)]].astype(float);n=np.cross(t[1]-t[0],t[2]-t[0]);n=n*np.sign(n[0])/np.linalg.norm(n)
        s[i]=[d,d*n[0],*p]
        if d>12:continue
        G.append(n@B.point_deriv(q,p))
        h.append(gap-d*n[0])
    return np.array(G),np.array(h),s
def initial(side):
    idx=np.arange(1,K+1)/K
    q=np.array([np.interp(idx,[0,.22,.40,.62,.82,1.],[0,.36,.31,.31,.12,-.12]),side*np.interp(idx,[0,.3,.65,1.],[0,.06,0.,-.04])]).T.ravel()
    return q
def solve(v,f,l,side,iterations=18,gap=.30):
    pv,pf=compact(to_body(v)*1000,f[(l[f]==side).all(1)])
    B=Bundle(pv,pf,side);garm=room(side)
    print('side',side,len(pv),len(pf),B.arc[-1],B.mass.min(),B.mass.max(),flush=True)
    q=initial(side)
    for k in range(iterations):
        G,h,s=constraints(B,q,garm,gap)
        val,grad,H=B.energy(q)
        step,alpha=constrained(H,grad,G,h)
        print(k,'val %.4f step %.6f'%(val,abs(step).max()),{i:round(float(r[0]),3) for i,r in s.items()},'tip',np.round(B.centre(q)[-1],3),flush=True)
        q+=min(.55,.075/(np.max(abs(step))+1e-9))*step
    return q,B
if __name__=='__main__':
    v,f,ids,m,l=get()
    q,B=solve(v,f,l,1)
    print(q.reshape(-1,2))

