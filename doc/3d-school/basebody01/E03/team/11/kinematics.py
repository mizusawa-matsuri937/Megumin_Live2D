"""Independent FK readout for E03/records/states.json. Only NumPy.
Input quaternions are scalar-first changes in the *parent rest world*.
Validates launch recipes independent of Blender, and offers a matrix check
for actual frames via compare_frame(rig, state).
"""
from __future__ import annotations
import hashlib, json, re
from pathlib import Path
import numpy as np

HERE=Path(__file__).resolve().parent
E=HERE.parents[1]
def read(p):return json.loads(p.read_text())
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
spec=read(HERE.parent/'02/bones.json')
joint=read(E.parent/'E02-neck/records/joints.json')
nominal={k:np.asarray(j['xyz']) for k,j in joint['joints'].items()}
bone={d['name']:d for d in spec}
names=list(bone)
H=np.array([d['head'] for d in spec])
T=np.array([d['tail'] for d in spec])
length=np.linalg.norm(T-H,axis=1)
origin=np.c_[H,np.ones(len(H))]
tails=np.c_[T,np.ones(len(T))]
rest=np.array([np.vstack([np.column_stack([np.array(b['axes_xyz']).T,b['head']]),[0,0,0,1]]) for b in spec])
parent=[names.index(b['parent']) if b['parent'] else -1 for b in spec]
assert all(k>p for k,p in enumerate(parent))
def qrot(q):
    q=np.asarray(q,float)
    ident=np.eye(3)
    v=q[:,1:]
    return (2.*q[:,0]**2-1.)[:,None,None]*ident+2.*v[:,:,None]*v[:,None,:]+2.*q[:,0,None,None]*np.cross(v[:,None,:],ident).transpose(0,2,1)

def calc(state):
    changes=state['q']
    assert not set(changes)-set(names)
    q=np.array([changes.get(k,[1.,0.,0.,0.]) for k in names])
    qerr=float(np.max(abs(np.linalg.norm(q,axis=1)-1.)))
    assert qerr<1.e-9
    R=qrot(q)
    shift=H-np.einsum('ijk,ik->ij',R,H)
    shift[names.index('root')]+=np.asarray(state['root'])
    M=np.tile(np.eye(4),(len(H),1,1))
    M[:,:3,:3]=R;M[:,:3,3]=shift
    for j,p in enumerate(parent):
        if p>=0:M[j]=M[p]@M[j]
    h=np.einsum('ijk,ik->ij',M,origin)[:,:3]
    t=np.einsum('ijk,ik->ij',M,tails)[:,:3]
    le=float(np.max(np.abs(np.linalg.norm(t-h,axis=1)-length)))
    return M,h,t,qerr,le

def compare_frame(rig,state):
    """Call inside Blender after frame_set(). No scene writes."""
    M,h,t,qe,le=calc(state)
    target=M@rest
    matrices=np.array([np.asarray(rig.pose.bones[n].matrix) for n in names])
    actual=np.array([np.asarray(rig.pose.bones[n].tail) for n in names])
    delta=np.linalg.norm(actual-t,axis=1)
    piv=np.linalg.norm(matrices[:,:3,3]-h,axis=1)
    angle=np.max(np.abs(target[:,:3,:3]-matrices[:,:3,:3]),axis=(1,2))
    return dict(ok=bool(max(delta.max(),piv.max())<1e-5 and angle.max()<1e-4),
        endpoint_error_BU=float(delta.max()),endpoint_bone=names[delta.argmax()],
        pivot_error_BU=float(piv.max()),pivot_bone=names[piv.argmax()],
        axis_component_error=float(angle.max()),axis_bone=names[angle.argmax()])

def unit(x):
    u=np.asarray(x,float)
    return u/np.linalg.norm(u)
def angle(x,y):
    u,v=unit(x),unit(y)
    return float(np.degrees(np.arctan2(np.linalg.norm(np.cross(u,v)),u@v)))
def rvec(M):
    a,b,c=M[:3,:3]-M[:3,:3].T
    v=np.array([c[1],a[2],b[0]])
    n=np.linalg.norm(v)
    return (np.degrees(np.arctan2(n,np.trace(M[:3,:3])-1))*v/max(n,1.e-12)).round(5).tolist()
def tpoint(M,p):
    return M[:3,:3]@p+M[:3,3]
def angles(M,h,t):
    d=t-h;dirs=dict(zip(names,d));T=dict(zip(names,M))
    def flex(a,b):return angle(dirs[a],dirs[b])
    def rel(a,b):return rvec(T[a][:3,:3].T@T[b][:3,:3])
    out=dict(neck_xyz=rel('upper_chest','head'),trunk_xyz=rel('pelvis','upper_chest'),pelvis_xyz=rel('root','pelvis'))
    for s in 'LR':
        def k(name):return name+'.'+s
        def flexion(a,b):return round(flex(k(a),k(b)),5)
        u=dirs[k('upper_arm')]
        out[s]=dict(elbow=flexion('upper_arm','forearm'),knee=flexion('thigh','shin'),
           upper_arm_from_down=round(angle(u,[0,0,-1]),5),
           sagittal_arm=round(float(np.degrees(np.arctan2(u[0],-u[2]))),5),
           forearm_twist=round(float(np.array(rel(k('forearm'),k('twist')))@unit(nominal[k('wrist')]-nominal[k('elbow')])),5),
           wrist_xyz=rel(k('twist'),k('hand')),hip_xyz=rel('pelvis',k('thigh')),
           ankle_xyz=rel(k('shin'),k('foot')),ball_xyz=rel(k('foot'),k('ball')),toes_xyz=rel(k('ball'),k('toes')))
    return out

def compare_nominal(k,ang):
    l=ang['L'];m=re.fullmatch(r'(E|K|Sside|Sfront|Npitch|Nyaw|Nroll|Bpitch|Bturn|Bside|L|T)([-+]?\d+)',k)
    if not m:return None
    mode,a=m.groups()
    value={'E':l['elbow'],'K':l['knee'],'Sside':l['upper_arm_from_down'],
           'Sfront':l['sagittal_arm'],'Npitch':ang['neck_xyz'][1],'Nyaw':ang['neck_xyz'][2],
           'Nroll':ang['neck_xyz'][0],'Bpitch':ang['trunk_xyz'][1],'Bturn':ang['trunk_xyz'][2],
           'Bside':-ang['trunk_xyz'][0],'L':-l['hip_xyz'][1],'T':l['forearm_twist']}[mode]
    return dict(label=int(a),actual=value,delta=round(value-int(a),5))

def audit():
    src={n:E/'records'/(n+'.json') for n in ('poses','states','transforms')}
    src['bones']=HERE.parent/'02/bones.json'
    hashes={k:digest(p) for k,p in src.items()}
    rows,states,targets=[read(src[k]) for k in ('poses','states','transforms')]
    main=[];covered=[];reports={};warnings=[];errors=[];count=0
    max_len=max_quat=max_match=max_roundtrip=0.
    metrics={}
    for row in rows:
        k=row['id'];f=row['frames'];report={};reports[k]=report
        if 'main' in row:
            main.append(k);covered.append(row['main'])
            if states[str(row['main'])]!=states[str(f['target'])]:errors.append(k+' main differs')
        if not set(['start','mid','target','return'])<=set(f):errors.append(k+' steps')
        for step,frame in f.items():
            covered.append(frame)
            st=states[str(frame)]
            if st['id']!=k or st['step']!=step:errors.append(k+' frame id')
            M,h,t,qerr,le=calc(st)
            max_quat=max(max_quat,qerr);max_len=max(max_len,le)
            if step in ('start','return'):
                max_roundtrip=max(max_roundtrip,float(np.max(abs(M-np.eye(4)))))
                if st['pole'] or st['glove'] or st['cuff'] or st['q'] or any(st['root']):errors.append(k+' rest')
            if st['pole']:
                active_digits=[b for b in st['q'] if bone[b]['group']=='hand' and (st['pole']=='both' or b.endswith('.L'))]
                if active_digits:errors.append(k+' duplicate grip')
            if step=='target':
                report['angles']=angles(M,h,t)
                target=targets[k]
                diff=max(float(np.max(abs(M[names.index(n)]-np.asarray(v)))) for n,v in target.items())
                max_match=max(max_match,diff)
                metric=compare_nominal(k,report['angles'])
                if metric:
                    metrics[k]=metric
                    if abs(metric['delta'])>2.:warnings.append(k+' angular difference > 2 deg')
            count+=1
    if sorted(covered)!=sorted(map(int,states)):errors.append('frame coverage')
    if main!=[f'P{i:02}' for i in range(20)]:errors.append('P-series order')
    if max_match>1.e-8 or max_len>1.e-8 or max_roundtrip>1.e-8:errors.append('kinematics mismatch')
    assert hashes=={k:digest(p) for k,p in src.items()},'Inputs changed during assessment'
    return dict(scope='Serialized FK controls, prior to Blender evaluation. Elbow and knee are spatial turns measured from straight. Front lift is sagittal projection, side lift is spatial from down. Trunk and head are relative rotation vectors. Bside positive bends toward character-left, hence -X. Upper limb twist is the relative helper angle projected on its own forearm axis. Angles in degrees. Warnings for label differences over two degrees.',
       hashes=hashes,rows=len(rows),poses=len(main),steps=count,frames_with_main=len(states),
       max_length_error_BU=max_len,max_quaternion_norm_error=max_quat,
       max_matrix_error_vs_transforms=max_match,max_reset_error=max_roundtrip,
       warnings=warnings,errors=errors,controls_consistent=not errors,
       label_comparison=metrics,targets=reports)

if __name__=='__main__':
    out=audit()
    (HERE/'kinematics.json').write_text(json.dumps(out,ensure_ascii=False,allow_nan=False,indent=1)+'\n')
    print({k:v for k,v in out.items() if k not in ('hashes','targets','label_comparison')})
    for k,row in out['label_comparison'].items():
        if abs(row['delta'])>.05:print(k,row)
