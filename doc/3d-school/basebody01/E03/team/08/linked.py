"""Sample every unique lower-body FK transform in the E03 state bank.
Exclusive to the current leg extraction, shorts and the lower rim of the shirt.
No Blender, no full-body data access.
"""
import sys,json,time,hashlib
from pathlib import Path
sys.dont_write_bytecode=True
import numpy as np
from scipy.spatial.transform import Rotation
from trials import D,SRC,BASE,read,warp,kernel,normals,region
import legs_v2
E=D.parents[1]
sys.path.insert(0,str(E/'src'))
import skin

def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def fk(state,bones):
    out={}
    for bone in bones:
        n=bone['name'];parent=bone['parent']
        h=np.asarray(bone['head'])
        Q=state['q'].get(n,[1,0,0,0])
        R=Rotation.from_quat(Q,scalar_first=True).as_matrix()
        t=h-R@h
        if n=='root':t+=np.asarray(state['root'])
        if parent:
            A,b=out[parent];R,t=A@R,A@t+b
        out[n]=(R,t)
    return out

def layer(key,kind):
    p,f,vi,fi=read(key)
    if key=='shirt_eval':
        sel=(p[f,2]<.758).any(1)
        ix,F=np.unique(f[sel],return_inverse=True)
        p,f,vi,fi=p[ix],F.reshape(-1,3),vi[ix],fi[sel]
    W={}
    for ids,w in skin.batches(p,kind):
        for n,x in w.items():W.setdefault(n,np.zeros(len(p)))[ids]=x
    assert np.max(np.abs(sum(W.values())-1))<1.e-6
    W={n:q/sum(W.values()) for n,q in W.items()}
    N,A=normals(p,f)
    def check(v,r):
        D,B=normals(v,f)
        ref=Rotation.from_quat(r[f].mean(1)).apply(N)
        return dict(negative_reference_normal_dot=int(np.sum((ref*D).sum(1)<0)),degenerate=int(np.sum(B<2e-14)),min_area_ratio=float(np.min(B/A)))
    return p,f,fi,W,check

def main():
    start=time.monotonic()
    original=skin.legs.__file__
    # The candidate and the Blender build should use identical weights.
    skin.legs=legs_v2
    mesh=kernel()
    files={k:E/'records'/(k+'.json')for k in ['states','poses','transforms']}
    files.update(bones=E/'team/02/bones.json',skin=Path(skin.__file__),legs=Path(legs_v2.__file__),spine=Path(skin.spine.__file__))
    ids={k:sha(path) for k,path in files.items()}
    states=json.loads(files['states'].read_text());bones=json.loads(files['bones'].read_text());target=json.loads(files['transforms'].read_text())
    layers=[layer('legs','body'),layer('shorts_eval','shorts'),layer('shirt_eval','shirt')]
    p,f=layers[0][:2];hip=region(p,f,.474,.746);knee=region(p,f,.246,.486,True)
    names=sorted(set().union(*(s[3].keys() for s in layers)))
    keys=[];index={};rows={};allstates={};issues=[];Tmax=0
    print('Affecting bones',names,flush=True)
    for frame,state in states.items():
        T=fk(state,bones)
        if state['step']=='target':
            for n,X in target[state['id']].items():
                a,b=T[n]
                Tmax=max(Tmax,np.abs(np.c_[a,b]-np.array(X)[:3,:]).max())
        key=np.concatenate([np.c_[T[n][0],T[n][1]]for n in names]).tobytes()
        if key not in index:
            qid=len(index);index[key]=qid
            M=[];checks={};F=[]
            for obj,(p,f,fi,w,check) in zip(['body','shorts','hem'],layers):
                v,r=warp(p,w,T)
                M.append(mesh(v,f));F.append(fi)
                checks[obj]=check(v,r)
                if obj=='body':
                    checks['hip_volume_ratio']=hip(v,r)['cap_volume_ratio']
                    checks['knee_L_volume_ratio']=knee(v,r)['cap_volume_ratio']
                if checks[obj]['negative_reference_normal_dot'] or checks[obj]['degenerate']:
                    issues.append([state['id'],frame,obj,checks[obj]])
            pairs={}
            for name,i,j in [('body',0,0),('shorts',1,1),('body_shorts',0,1),('shorts_hem',1,2),('body_hem',0,2)]:
                a=M[i].check(M[j],ignore_shared=i==j,overlap_only=i==j)
                if 'face_ids' in a:
                    l,m=a['face_ids'];a['global_face_ids']=[int(F[i][l]),int(F[j][m])]
                if a['contacts']:issues.append([state['id'],frame,name,a['contacts']])
                pairs[name]=a
            rows[qid]=dict(first_frame=int(frame),name=state['id'],step=state['step'],checks=checks,pairs=pairs)
            if qid%25==0:print(qid,'distinct lower transforms',len(issues),'flags',flush=True)
        allstates[frame]=index[key]
    minimum={k:min(row['pairs'][k].get('distance_BU',0) for row in rows.values())for k in ['body_shorts','shorts_hem','body_hem']}
    report=dict(source=ids,original_skin_module=Path(original).name,weight_module='legs_v2.py',
        source_changed_during_run=[k for k,f in files.items() if ids[k]!=sha(f)],
        scope='Numerical E03 state bank FK with skin.batches and legs_v2.bilateral. Lower body local region subset only, entire evaluated shorts, shirt triangles meeting Z<.758. Identical local bone transforms reuse one test. No arm/hand/head/foot contacts. Shared vertices excluded from self tests.',
        layer_counts=[[len(p),len(f)]for p,f,*_ in layers],bones=names,
        summary=dict(frames=len(states),poses=len(set(s['id']for s in states.values())),distinct=len(index),max_target_fk_error=float(Tmax),minimum_BU=minimum,issues=issues,seconds=time.monotonic()-start),
        frame_index=allstates,unique=rows)
    print(report['summary'],flush=True)
    (D/'linked.json').write_text(json.dumps(report,indent=1,allow_nan=False)+'\n')
if __name__=='__main__':main()
