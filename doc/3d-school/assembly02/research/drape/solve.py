"""Material-frame static rod model. Internal length unit is 0.001 BU.
The source sculpt defines rest angles; gravity, bending, and unilateral
triangular garment support solve the sagittal bending increment. Original
transverse shaping of each lock is constrained throughout.
"""
from store_io import *
import ctypes as C
import subprocess,time
with tempfile.TemporaryDirectory(prefix='contact-',dir=ROOT) as temp:
    dll=Path(temp)/'support.dylib'
    subprocess.run(['clang++','-std=c++17','-dynamiclib','-O3','support.cpp','-o',str(dll)],check=True,cwd=ROOT)
    D=C.CDLL(str(dll))
D.contacts.argtypes=[C.c_void_p]*4;D.contacts.restype=None
zroot=.399
Z0=(M[2,3]+zroot*S)*1000
def sections(v,f,N=280):
    t=v[f]; x,y,z=t.transpose(2,0,1);bot=z.min(1);top=z.max(1)
    stations=np.linspace(Z0,z.min()+.06,N+1)
    sec=[]
    for z0 in stations:
        p=t[(bot<z0)&(top>=z0)]
        q=np.roll(p,-1,axis=1)
        k=p[:,:,2]<z0
        u,t2=k & ~np.roll(k,-1,axis=1),~k & np.roll(k,-1,axis=1)
        def intersect(a,b):
            return a[:,:2]+(b[:,:2]-a[:,:2])*((z0-a[:,2:3])/(b[:,2:3]-a[:,2:3]))
        a,b=intersect(p[u],q[u]),intersect(p[t2],q[t2])
        w=a[:,0]*b[:,1]-b[:,0]*a[:,1]
        xy=((a+b)*w[:,None]).sum(0)/(3*w.sum())
        sec.append([*xy,z0,abs(.5*w.sum())])
    return np.array(sec)
def cub(s):
    # smooth angular interpolation and a quadratic root transition
    r=np.abs(s);return (np.maximum(0,2-r)**3-4*np.maximum(0,1-r)**3)/6
def qp(H,g,A,b):
    # Minimize .5*dHd + g^T d, subject to A*d >= b.
    u=-np.linalg.solve(H,g)
    if len(b)==0:return u,np.empty(0)
    W=np.linalg.solve(H,A.T);K=A@W;v=b-A@u
    n=len(b);I=[];lam=np.zeros(n)
    for k in range(100):
        viol=(v-K@lam)/np.sqrt(np.maximum(np.diag(K),1.e-10))
        viol[I]=-1e4
        if viol.max()<=1e-7:break
        I.append(int(viol.argmax()))
        for _ in range(60):
            ll=np.linalg.solve(K[np.ix_(I,I)]+np.eye(len(I))*1.e-11,v[I])
            if ll.min()>-1e-11:
                lam[I]=ll
                break
            old=lam[I];ix=ll<0;rat=old[ix]/(old[ix]-ll[ix]);step=rat.min()
            lam[I]=old+step*(ll-old)
            I=[i for i in I if lam[i]>1.e-10]
            if not I:break
    return u+W@lam,lam
class Rod:
    def __init__(self,v,f,gar,labels,key,stiff=31,step=7,margin=.26):
        self.key=key;self.v=v;self.f=f
        a=sections(v,f)
        self.station=a;self.hs=(a[0,2]-a[-1,2])/(len(a)-1);self.d=a[0,2]-a[:,2]
        self.gar=gar;self.gid=labels;self.h=Mesh(v,f)
        self.q0=a[:,:3]
        self.margin=margin
        self.c=np.arange(1,int(self.d[-1]/step)+3)*step
        # Hessian of bending energy, measured on material arclength
        B=cub((self.d[:,None]-self.c)/step)
        u=np.clip(self.d/(step*1.4),0,1)
        B[:,0]+=cub(self.d/step)+cub(self.d/step+1)
        B*=((3-2*u)*u*u)[:,None]
        self.B=B; self.Bm=.5*(B[1:]+B[:-1])
        e=np.diff(self.q0,axis=0);self.x=e[:,0];self.z=e[:,2]
        self.ds=np.linalg.norm(e,axis=1)
        weight=(a[:,3]/a[:,3].max())
        dm=.5*(weight[1:]+weight[:-1])*(-self.z)
        self.mg=dm[::-1].cumsum()[::-1]-.5*dm
        k=stiff**3*(.035+.965*.5*(weight[1:]+weight[:-1]))/self.ds
        self.K=np.diff(B,axis=0).T@(k[:,None]*np.diff(B,axis=0))
        self.K+=np.eye(len(self.c))*1.e-7

    @staticmethod
    def integrate(a):
        return np.cumsum(np.concatenate([np.zeros_like(a[:1]),a]),axis=0)
    def update(self,beta):
        q=self.Bm@beta
        co,si=np.cos(q),np.sin(q)
        dx=self.x*co-self.z*si; dz=self.x*si+self.z*co
        self.X=self.integrate(dx-self.x)
        self.Z=self.integrate(dz-self.z)
        self.Xd=self.integrate(-dz[:,None]*self.Bm)
        self.Zd=self.integrate(dx[:,None]*self.Bm)
        self.theta=self.B@beta
        self.bend=.5*(beta@self.K@beta)
        self.grav=self.mg@(dz-self.z)
        self.grad=self.K@beta+self.Bm.T@(self.mg*dx)
        self.H=self.K+self.Bm.T@((-self.mg*dz)[:,None]*self.Bm)
    def offset(self,d,u):
        theta=np.interp(d,self.d,self.theta)
        return np.interp(d,self.d,self.X)+u*(np.cos(theta)-1),np.interp(d,self.d,self.Z)+u*np.sin(theta)
    def shape(self,v):
        u=v.copy().astype('d')
        ix=v[:,2]<Z0
        d=Z0-v[ix,2]
        du=v[ix,0]-np.interp(d,self.d,self.q0[:,0])
        dx,dz=self.offset(d,du)
        u[ix,0]+=dx;u[ix,2]+=dz
        return u
    def contacts(self):
        out=np.full((40,7),1e60)
        v=np.ascontiguousarray(self.shape(self.v))
        D.contacts(self.h.ptr,v.ctypes.data,self.gar.ptr,out.ctypes.data)
        out=out[out[:,0]<5.]
        self.con=out
        rows=[]
        for gap,x,y,z,dz,idx,gidx in out:
            # Recover barycentrics in the posed triangle.
            ii=self.f[int(idx)];a,b,c=v[ii]
            t1,t2=np.linalg.lstsq(np.stack((b-a,c-a)).T,np.array([x,y,z])-a,rcond=None)[0]
            d=Z0-self.v[ii,2];u=self.v[ii,0]-np.interp(d,self.d,self.q0[:,0])
            i=np.clip(np.floor(d/self.hs).astype(int),0,len(self.d)-2);t=np.clip((d-self.d[i])/self.hs,0,1)
            sample=lambda a:a[i]*(1-t)[:,None]+a[i+1]*t[:,None]
            q=np.interp(d,self.d,self.theta)
            j=sample(self.Xd)+dz*sample(self.Zd)+((dz*np.cos(q)-np.sin(q))*u)[:,None]*sample(self.B)
            rows.append(np.array([1-t1-t2,t1,t2])@j)
        self.J=np.array(rows).reshape(-1,len(self.c))
        return self.J,self.margin-out[:,0]
    def solve(self,N=45):
        beta=np.interp(self.c,[0,10,30,60,80,115,135],[0,.26,.42,.33,.29,.24,.19])
        t=time.time();best=None
        for k in range(N):
            self.update(beta);J,b=self.contacts()
            step,lam=qp(self.H,self.grad,J,b)
            lam=lam.clip(min=0)
            residual=np.linalg.norm(self.grad-J.T@lam)/max(np.linalg.norm(self.grad),1.e-6)
            cg=sorted([(int(self.gid[int(q[-1])]),round(float(q[3]),1),round(float(a),2),round(float(q[0]),4))for q,a in zip(self.con,lam) if a>.0001])
            note=dict(step=k,min_gap=float(np.min(self.con[:,0],initial=1e6)),bend_energy=float(self.bend),gravity_energy=float(self.grav),gradient_relative=float(residual),max_step=float(abs(step).max()))
            print(self.key,k,'%.2fs'%(time.time()-t),[round(float(x),6) for x in list(note.values())[1:]],cg,flush=True)
            if note['min_gap']>0 and cg and (best is None or residual<best[0]):
                best=(residual,beta.copy(),note,self.con.copy(),lam)
            if residual<2.e-6 and note['min_gap']>self.margin-1.e-6:break
            alpha=min(1.,.08/max(1.e-8,abs(step).max()),1. if k<4 else .62)
            beta+=alpha*step
        assert best is not None
        residual,beta,note,con,lam=best
        self.update(beta)
        meta=dict(note=note,angles_rad=beta.tolist(),knot_depth=self.c.tolist(),contact=[dict(garment=int(self.gid[int(row[-1])]),xyz_BU=(row[1:4]*.001).tolist(),force_front=float(l),force_up=float(row[4]*l),clearance_x_BU=float(row[0]*.001)) for row,l in zip(con,lam) if l>1.e-6])
        posed=self.shape(self.q0)
        arc=float(np.linalg.norm(np.diff(posed,axis=0),axis=1).sum())
        print('length',self.ds.sum(),arc,'tip',self.shape(self.v)[np.argmin(self.v[:,2])],'angles',np.round(np.degrees(beta),1),flush=True)
        meta.update(arc0=float(self.ds.sum()),arc=arc,tip=self.shape(self.v)[np.argmin(self.v[:,2])].tolist())
        return meta
def main():
    stiffness=31.
    margin=.25
    g,j,obj=garment()
    cloth=Mesh(1000*g,j)
    v,f,ids,m,l=get()
    res=v.copy();meta={}
    for side,key in [(-1,'R'),(1,'L')]:
        a,b=compact(to_body(v)*1000,f[(l[f]==side).all(1)])
        r=Rod(a,b,cloth,obj,key,stiffness,margin=margin)
        meta[key]=r.solve()
        i=(l==side)&(v[:,2]<zroot)
        res[i]=to_d02(r.shape(to_body(v[i])*1000)*.001).astype('f')
        np.savetxt(ROOT/('arc_'+key+'.csv'),np.c_[r.q0,r.shape(r.q0),r.theta,r.station[:,3]],delimiter=',',header='x0,y0,z0,x,y,z,theta,area')
    pa=patch(v,f,ids,m,l,res)
    target=ROOT/'patch.npz'
    if target.exists():
        with np.load(target) as archived:
            for k,vv in pa.items():assert np.array_equal(archived[k],vv),k
        print("Reproduced all stored patch arrays.")
    else:
        np.savez_compressed(target,**pa)
    (ROOT/'solve.json').write_text(json.dumps(meta,indent=1)+'\n')
if __name__=='__main__':main()
