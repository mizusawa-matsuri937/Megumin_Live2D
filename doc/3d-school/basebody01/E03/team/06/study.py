"""H02-S/G02 isolated-world FK trials, independent of Blender. No .blend IO."""
from pathlib import Path
import json
import time
import numpy as np
from scipy.spatial.transform import Rotation
from scipy.spatial import cKDTree
from hands import *

WORK=HERE.parents[1]/'work'
def get(name,key='v'):
    with np.load(WORK/(name+'.npz')) as f:
        return f[key]

def deform(p,side,pose,strength=1.,linear=False,raw_rot=None,wd=None):
    """Quaternion relative FK and dual-quaternion blend, no scales."""
    if wd is None:wd=weights(p,side)
    if raw_rot is None:raw_rot=rotations(side,pose,strength)
    qd={}; posed={}; tm={}
    for root in ('hand','palm'):
        qd[root+'.'+side]=np.array([0,0,0,1.,0,0,0,0])
        tm[root+'.'+side]=np.eye(4)
    for d,pts in pivots(side).items():
        M=np.eye(3); t=np.zeros(3)
        loc=[]
        for j in range(3):
            name=f'{d}.{j+1:02d}.{side}'
            center=M@pts[j]+t
            M=M @ Rotation.from_rotvec(raw_rot[name],degrees=True).as_matrix()
            t=center-M@pts[j]
            loc.append(center)
            r=Rotation.from_matrix(M).as_quat()
            dual=np.r_[(r[3]*t+np.cross(t,r[:3]))*.5, -.5*np.dot(t,r[:3])]
            qd[name]=np.r_[r,dual]
            tm[name]=np.block([[M,t[:,None]], [np.array([0.,0.,0.,1.])]])
        loc.append(M@pts[3]+t)
        posed[d]=np.stack(loc)
    if not len(p):return None,posed
    weights_m=np.column_stack(list(wd.values()))
    D=np.stack([qd[n] for n in wd])
    if linear:
        A=(weights_m @ np.stack([tm[n][:3,:].ravel() for n in wd])).reshape(len(p),3,4)
        return np.einsum('nij,nj->ni',A[:,:,:3],p)+A[:,:,3],posed
    dots=D[:,:4] @ D[:,:4].T
    s=np.where(dots>=0,1.,-1.)
    a=(weights_m*s[np.argmax(weights_m,axis=1)])@D
    a/=np.linalg.norm(a[:,:4],axis=1)[:,None]
    q,s,d,h=a[:,:3],a[:,3:4],a[:,4:7],a[:,7:]
    out=p+2*(np.cross(q,np.cross(q,p)+s*p)+s*d-h*q+np.cross(q,d))
    return out,posed

def rod_distance(p,side):
    c,u,r,d=rod(side)
    rel=p-c
    return np.linalg.norm(rel-np.outer(rel@u,u),axis=1)-r

def probe_kinematics():
    report={}
    for side in 'LR':
        for pose in ANGLES:
            pts=deform(np.empty((0,3)),side,pose)[1]
            key=side+'/'+pose
            rel=[]
            for d,r in pts.items():
                ds=np.linalg.norm(np.diff(r,axis=0),axis=1)
                ds0=np.linalg.norm(np.diff(pivots(side)[d],axis=0),axis=1)
                rel+=list(ds/ds0-1)
            entry=dict(max_bone_relative_error=float(np.max(np.abs(rel))),tips={d:r[-1].tolist() for d,r in pts.items()})
            if pose in ('half','rod'):
                h=N01['left_hand_landmarks'][pose]
                dif=[];ref=[]
                for d,ar in pts.items():
                    d0='little' if d=='pinky' else d
                    r=world(local(h[d0],'L'),side)
                    dif+=list(np.linalg.norm(ar-r,axis=1))
                    ds=np.linalg.norm(np.diff(r,axis=0),axis=1)
                    ds0=np.linalg.norm(np.diff(pivots(side)[d],axis=0),axis=1)
                    ref+=list(ds/ds0-1.)
                entry.update(mean_to_sample=float(np.mean(dif)),peak_to_sample=max(dif),reference_bone_rel_max=max(np.abs(ref)))
            report[key]=entry
    (HERE/'kinematics.json').write_text(json.dumps(report,indent=2)+'\n')
    print({k:(v['mean_to_sample'],v['peak_to_sample']) for k,v in report.items() if 'mean_to_sample' in v})
    return report

def stats(a):
    return dict(zip(('min','mean','median','p99','max'),[float(x) for x in (a.min(),a.mean(),*np.percentile(a,[50,99]),a.max())]))

def read_fit():
    data={}
    for side in 'LR':
        for part in ['hand','glove']:
            path=WORK/(part+side+'.npz')
            if not path.exists():continue
            with np.load(path) as f:
                data[part+side]=dict(fields={k:[list(f[k].shape),str(f[k].dtype)] for k in f.files})
    print(data)
    return data
if __name__=='__main__':
    probe_kinematics()
    read_fit()
