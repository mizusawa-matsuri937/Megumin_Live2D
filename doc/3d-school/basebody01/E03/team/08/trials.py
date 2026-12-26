"""Numerical E03 local thigh/saddle/knee QA. Does not open Blender.
Inputs are the exact local N01 data extracted by E03/src/extract.py.
Outputs remain next to this script, including the temporary BVH compilation.
"""
from pathlib import Path
import sys,os,json,tempfile,time,hashlib,resource
sys.dont_write_bytecode=True
import numpy as np
from scipy.spatial.transform import Rotation
import legs
D=Path(__file__).resolve().parent
SRC=D.parents[1]/'work'
BASE=D.parents[2]
sys.path.insert(0,str(BASE/'E01/src'))
from hair_check import _geom
sys.path.pop(0)

def kernel():
    with tempfile.TemporaryDirectory(dir=D,prefix='bvh-') as tmp:
        old=os.environ.get('CLANG_MODULE_CACHE_PATH');cache=tempfile.tempdir
        try:
            os.environ['CLANG_MODULE_CACHE_PATH']=tmp+'/modules'
            tempfile.tempdir=tmp
            return _geom().Mesh
        finally:
            tempfile.tempdir=cache
            if old:os.environ['CLANG_MODULE_CACHE_PATH']=old
            else:os.environ.pop('CLANG_MODULE_CACHE_PATH',None)

def read(key):
    with np.load(SRC/(key+'.npz')) as data:
        V,F=data['v'].astype('d'),data['f']
        vi,fi=data['ids'],data['faces']
        if key=='legs':
            # The common source crop includes fragments of both forearms.
            take=np.isin(data['E02 Region'],[3,4,15,16,17,25,26,27])
            F,fi=F[take],fi[take]
            ix,local=np.unique(F,return_inverse=True)
            F=local.reshape((-1,3)).astype('i')
            V,vi=V[ix],vi[ix]
    return V,F,vi,fi

def motion(hip=0,knee=0,side=0,rhip=0,rknee=0,rside=0):
    out={'pelvis': (np.eye(3),np.zeros(3))}
    for key,h,k,s in (('L',hip,knee,side),('R',rhip,rknee,-rside)):
        H=Rotation.from_euler('yx',[-h,s],degrees=True).as_matrix()
        K=Rotation.from_euler('y',k,degrees=True).as_matrix()
        p,q=map(np.asarray,(legs.HIP[key],legs.KNEE[key]))
        out['thigh.'+key]=(H,p-H@p)
        out['shin.'+key]=(H@K,p+H@(q-p-K@q))
    return out

def first(p,strict_mode=False):
    x,y,z=p.T
    hip=legs._hip(p)
    left=legs._switch(y,.002+.038*legs._blend((z-.533)/.078),.25)
    out={'pelvis':1-hip}
    for side,t in [('L',left),('R',1-left)]:
        h=hip*t
        if strict_mode:
            h=1-legs.weights(p,side)['pelvis']
            if side=='L':out['pelvis']=1-h
            else:out['pelvis']-=h
        span=.052+.045*legs._blend((.024-(x-.038))/.065)
        b=h*legs._switch(.369-z,span,.20)
        out['thigh.'+side]=h-b
        out['shin.'+side]=b
    return out

def strict(p):
    left=legs.weights(p,'L')
    right=legs.weights(p,'R')
    return {**left,**right,'pelvis':left['pelvis']+right['pelvis']-1}

def step(p):
    h=legs._switch(.619-p[:,2],.045,.45)
    s=legs._switch(.369-p[:,2],.035,.45)
    return {'pelvis':1-h,**{k+t:w*(p[:,1]*sg>=0 if sg>0 else p[:,1]*sg>0)
                for k,w in [('thigh.',h-s),('shin.',s)]for t,sg in [('L',1),('R',-1)]}}

def warp(v,w,m,lbs=False):
    # Quaternion convention (x,y,z,w), dual d=.5*[t,0]*q.
    out=np.zeros_like(v)
    D=[];Q=[]
    for n,weights in w.items():
        R,t=m[n];q=Rotation.from_matrix(R).as_quat(canonical=True)
        d=.5*np.r_[q[3]*t+np.cross(t,q[:3]), -t@q[:3]]
        if lbs:out+=weights[:,None]*(v@R.T+t)
        D.append(d);Q.append(q)
    W=np.column_stack(list(w.values()))
    assert np.allclose(W.sum(1),1,rtol=1e-7,atol=2e-8) and W.min()>-2e-8
    r=W@np.array(Q)
    den=np.linalg.norm(r,axis=-1,keepdims=True)
    r/=den
    if not lbs:
        d=(W@np.array(D))/den
        T=2*(-d[:,3,None]*r[:,:3]+r[:,3,None]*d[:,:3]-np.cross(d[:,:3],r[:,:3]))
        out=Rotation.from_quat(r).apply(v)+T
    return out,r

def normals(P,F):
    V=P[F]
    x=np.cross(V[:,1]-V[:,0],V[:,2]-V[:,0])
    twice_area=np.linalg.norm(x,axis=-1)
    return x/np.maximum(twice_area[:,None],1e-16),twice_area

def edges(F):
    e=np.vstack((F[:,[0,1]],F[:,[1,2]],F[:,[2,0]]))
    pair=np.sort(e,axis=1)
    _,ix,n=np.unique(pair,axis=0,return_index=True,return_counts=True)
    return pair[ix],e[ix[n==1]]

def cap(P,F,E,labels):
    # Close the three or two cut loops at their respective barycentres.
    a,b,c=np.moveaxis(P[F],1,0)
    V=np.einsum('ij,ij->i',a,np.cross(b,c)).sum()
    for k in np.unique(labels):
        e=E[labels==k]
        V+=np.cross(P[e[:,1]],P[e[:,0]]).sum(0)@P[e[:,0]].mean(0)
    return V/6

def region(p,f,z0,z1,left=False):
    c=p[f].mean(1)
    mask=(c[:,2]>=z0)&(c[:,2]<=z1)
    if left: mask &= c[:,1]>0
    T=f[mask]
    E,B=edges(T)
    z=p[B[:,0],2]; y=p[B[:,0],1]
    label=np.where(abs(z-z0)<abs(z-z1),np.where(y>0,0,1),2)
    if left:label=np.where(label==2,2,0)
    vol=cap(p,T,B,label)
    N,A=normals(p,T)
    length=lambda v:np.linalg.norm(v[E[:,1]]-v[E[:,0]],axis=-1)
    L=length(p)
    def summary(v,r):
        D,R=normals(v,T)
        ref=Rotation.from_quat(r[T].mean(1)).apply(N)
        dots=(ref*D).sum(1)
        return dict(cap_volume_ratio=float(cap(v,T,B,label)/vol),flipped_reference_dot=int((dots<0).sum()),
            min_normal_dot=float(dots.min()),edge_ratio=np.quantile(length(v)/L,[0,.01,.5,.99,1]).tolist(),
            area_ratio=np.quantile(R/A,[0,.01,.5,.99,1]).tolist(),degenerate=int((R<2e-14).sum()))
    return summary

def compare(probes,variants,verbose=True):
    Mesh=kernel()
    p,f,vi,fi=read('legs')
    c,t,ci,ti=read('shorts_eval')
    hip=region(p,f,.474,.746)
    knee=region(p,f,.246,.486,True)
    records={}
    for tag,(fn,lbs) in variants.items():
        w=fn(p);g=fn(c)
        rows=records[tag]={}
        for name,args in probes.items():
            m=motion(*args)
            start=time.monotonic()
            v,r=warp(p,w,m,lbs);q,_=warp(c,g,m,lbs)
            elapsed=time.monotonic()-start
            B=Mesh(v,f);S=Mesh(q,t)
            bc,samp=B.check(S,contact_cap=16)
            self_,sa=B.check(B,ignore_shared=True,overlap_only=True,contact_cap=16)
            self_short,sb=S.check(S,ignore_shared=True,overlap_only=True,contact_cap=16)
            def sample(arr,af,bf):
                return [[int(af[int(row[0])]),int(bf[int(row[1])])] for row in arr[:6]]
            h=hip(v,r);k=knee(v,r)
            rows[name]=dict(angles=args,hip=h,knee_L=k,body_short=bc,body_self=self_,short_self=self_short,
                  first_global_face_pairs=dict(body_shorts=sample(samp,fi,ti),body=sample(sa,fi,fi),shorts=sample(sb,ti,ti)),
                  compute_seconds=elapsed,max_displacement=float(np.max(np.linalg.norm(v-p,axis=-1))),
                  left_hip_right_leg_shift=float(np.max(np.linalg.norm(v-p,axis=-1)[(p[:,2]<.565)&(p[:,1]<0)])))
            if verbose:
                print(tag,name,'body/short/both',self_['contacts'],self_short['contacts'],bc['contacts'],
                      'gap',round(1e6*bc.get('distance_BU',0),1),'hip/knee inv',h['flipped_reference_dot'],k['flipped_reference_dot'],
                      'vol',round(h['cap_volume_ratio'],3),round(k['cap_volume_ratio'],3),
                      'edge',np.round([h['edge_ratio'][0],h['edge_ratio'][-1],k['edge_ratio'][0],k['edge_ratio'][-1]],3),flush=True)
    return records

if __name__=='__main__':
    probes=dict(rest=(),hip_L_45=(45,),hip_L_90=(90,),side_L=(0,0,25),
        sit=(90,90,0,90,90),knee_L_90=(0,90),knee_L_120=(0,120))
    variants={'step_LBS':(step,True),'strict_DQ':(lambda p:first(p,True),False),'mixed_DQ':(first,False)}
    data=compare(probes,variants)
    (D/'experiment.json').write_text(json.dumps(data,indent=1,allow_nan=False)+'\n')
