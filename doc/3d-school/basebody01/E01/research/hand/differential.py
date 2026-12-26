"""Local Jacobians at every native sample and transported triangle normals.
This tests posing only. Blender custom normals are checked independently after assembly.
"""
from pathlib import Path
import sys, json, hashlib, time
import numpy as np
here=Path(__file__).resolve().parent
E=here.parents[1]
sys.path.insert(0,str(E/'src'))
import hand as m

def properties(P,Q,F,pose):
    D=m._path(m.STRENGTH[pose])
    active=np.flatnonzero(P[:,2]<.535)
    inverse=np.empty((len(P),3,3),'f')
    inverse[:]=np.eye(3)
    det=np.ones(len(P),float)
    for j in range(0,len(active),50000):
        k=active[j:j+50000]
        d=m._jacobian(P[k].astype(float),D,m.STRENGTH[pose])
        a,b,c=d.transpose(1,0,2)
        cof=np.stack([np.cross(b,c),np.cross(c,a),np.cross(a,b)],axis=1)
        inverse[k]=cof
        det[k]=np.einsum('ni,ni->n',a,cof[:,0])
    rng=np.random.default_rng(85321)
    picks=rng.choice(len(P),12000,replace=False)
    n=rng.normal(size=(len(picks),3));n/=np.linalg.norm(n,axis=1)[:,None]
    trans=m.transport_normals(P[picks],n,pose)
    jac=m._jacobian(P[picks].astype(float),D,m.STRENGTH[pose])
    truth=np.linalg.solve(jac,n[...,None])[...,0]
    truth/=np.linalg.norm(truth,axis=1)[:,None]
    err=np.linalg.norm(trans-truth,axis=1)
    q=[0,.0005,.01,.5,.99,.9995,1]
    lo=1.;amin=1.;amax=1.;opposite=0;nclose=0
    area0=area1=0.
    for j in range(0,len(F),70000):
        ids=F[j:j+70000]
        a,b,c=P[ids.T].astype(float)
        n=np.cross(b-a,c-a)
        a,b,c=Q[ids.T].astype(float)
        n2=np.cross(b-a,c-a)
        areas=np.linalg.norm(n,axis=1);areas2=np.linalg.norm(n2,axis=1)
        area0+=areas.sum();area1+=areas2.sum()
        ratio=areas2/areas
        amin=min(amin,float(ratio.min()));amax=max(amax,float(ratio.max()))
        t=np.einsum('ni,nij->nj',n,inverse[ids[:,0]])
        cos=np.einsum('ni,ni->n',t,n2)/(areas2*np.linalg.norm(t,axis=1))
        opposite+=int((cos<=0).sum())
        nclose+=int((cos<.99).sum())
        lo=min(lo,float(cos.min()))
    return dict(active_vertices=len(active),vertices=len(P),faces=len(F),reference_normal_samples=len(picks),
        cofactor_vs_solve_max_error=float(err.max()),quantiles=q,determinant=np.quantile(det,q).tolist(),
        nonpositive_jacobians=int((det<=0).sum()),area_ratio=float(area1/area0),single_face_area_ratio=[amin,amax],
        mapped_face_min_cos=lo,mapped_faces_cos_below_0_99=nclose,mapped_faces_nonpositive=opposite)

def run():
    d=np.load(E/'work/hand.npz')
    H,G,HF,GF=(d[k] for k in ['H','G','HF','GF'])
    report={'hash_script_sha256':hashlib.sha256((E/'src/hand.py').read_bytes()).hexdigest()}
    landmarks={'units':'BU after matrices. H02-S index–pinky MCP/PIP/DIP/tip. Thumb CMC/MCP/IP/tip. Trial centers, not a rigid rig.','poses':{}}
    for pose in ['open','half','rod']:
        h,g,meta=m.deform(H,G,pose)
        if pose!='open':
            report[pose]={}
            for name,a,b,f in [('H02-S',H,h,HF),('G02',G,g,GF)]:
                x=properties(a,b,f,pose);print(pose,name,x,flush=True);report[pose][name]=x
        sets={}
        for side in ['L','R']:
            M=d[side].astype(float)
            joints={k:(np.asarray(v)@M[:3,:3].T+M[:3,3]).tolist() for k,v in meta['joints'].items()}
            segments={k:np.linalg.norm(np.diff(j,axis=0),axis=1).tolist() for k,j in joints.items() if np.asarray(j).ndim>1}
            sets[side]=dict(world_BU=joints,landmark_chords_BU=segments)
        landmarks['poses'][pose]=sets
    (here/'differential.json').write_text(json.dumps(report,indent=2)+'\n')
    (here/'joints.json').write_text(json.dumps(landmarks,indent=2)+'\n')
if __name__=='__main__':run()
