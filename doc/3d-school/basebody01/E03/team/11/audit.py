"""Read-only rig QA. No scene edits, no bpy import, no access to .blend files.
audit(rig,body) at rest; pose(rig) at any frame. A CSR cache of real assigned
deform weights supports frame_metrics(rig,V0,V,F). V0/V in world BU, F actual
evaluated triangles in global vertex indices. clear_cache() after the last pose.
"""
from __future__ import annotations
from functools import lru_cache
from pathlib import Path
from array import array
import ctypes as C
import hashlib, json, os, shutil, subprocess, sys, tempfile, time
import numpy as np

HERE=Path(__file__).resolve().parent
B=HERE.parents[2]
def read(p):return json.loads(p.read_text())
def sig(a):return hashlib.sha256(np.ascontiguousarray(a)).hexdigest()
SPECPATH=HERE.parent/'02/bones.json'
SPEC={r['name']:r for r in read(SPECPATH)}
N01=read(B/'E02-neck/qa/reopened.json')
J=read(B/'E02-neck/records/joints.json')['joints']
SPAN=read(B/'E02/records/merge.json')['spans']
DIGITS=('thumb','index','middle','ring','pinky')
CACHE={}
def clear_cache(): CACHE.clear()
def field(d,k,n=1,t='i'):
    out=np.empty(len(d)*n,dtype=t)
    d.foreach_get(k,out)
    return out.reshape(-1,n) if n>1 else out
def xyz(d): return field(d,'co',3,'f')
def matrix(m):return np.asarray(m,dtype=float)
def err(m):return float(np.max(np.abs(m)))
def diff(a,b):return float(np.linalg.norm(np.asarray(a)-np.asarray(b)))
def flag(data,test,name):
    if not test:data['issues'].append(name)
def finish(data):
    data['ok']=not data['issues']
    return data

@lru_cache(None)
def kernel():
    compiler=shutil.which('clang++') or shutil.which('g++')
    if not compiler: raise RuntimeError('C++17 compiler required')
    with tempfile.TemporaryDirectory(dir=HERE,prefix='frame-') as tmp:
        target=Path(tmp)/'frame.so'
        flags=['-dynamiclib'] if sys.platform=='darwin' else ['-shared','-fPIC']
        env=dict(os.environ,TMPDIR=tmp,TEMP=tmp,TMP=tmp,CLANG_MODULE_CACHE_PATH=tmp+'/modules')
        subprocess.run([compiler,'-std=c++17','-O3','-fno-fast-math','-ffp-contract=off',*flags,
                        str(HERE/'frame.cpp'),'-o',str(target)],check=True,env=env)
        lib=C.CDLL(str(target))
        u,p=C.c_uint32,C.c_void_p
        lib.check_frame.argtypes=[u,u]+[p]*7+[u,u,p,u,p,p,p]
        lib.check_edges.argtypes=[u,u]+[p]*6
        for name in ('check_frame','check_edges'):getattr(lib,name).restype=C.c_int
        return lib

def pose(rig):
    """Rig-local pose with independent nonconnected-child pivot check."""
    d=dict(issues=[],bones=len(rig.pose.bones))
    de=[];dh=[];orth=[];det=[];rest=[];scale=[];dg=[];nonfinite=[]
    for pb in rig.pose.bones:
        k=pb.name; b=pb.bone
        M=matrix(pb.matrix); R=M[:3,:3]; R0=matrix(b.matrix_local)
        if not np.isfinite(M).all():
            nonfinite.append(k);continue
        de.append((abs(diff(pb.head,pb.tail)-diff(b.head_local,b.tail_local)),k))
        orth.append((err(R.T@R-np.eye(3)),k))
        det.append((float(np.linalg.det(R)),k))
        rest.append((err(M-R0),k))
        scale.append((err(np.asarray(pb.scale)-1),k))
        if pb.parent and k not in ('world','root'):
            p=pb.parent
            predicted=matrix(p.matrix)@np.linalg.solve(matrix(p.bone.matrix_local),R0[:,3])
            dh.append((diff(predicted[:3],pb.head),k))
        if b.use_connect and pb.parent:
            dg.append((diff(pb.head,pb.parent.tail),k))
    d['nonfinite']=nonfinite
    flag(d,not nonfinite,'nonfinite')
    for key,values,eps in (('max_length_error_BU',de,2e-6),('max_pivot_delta_BU',dh,2e-6),
                           ('max_connected_gap_BU',dg,2e-6),('max_orthogonality',orth,1e-4),
                           ('max_basis_scale_error',scale,1e-6),('max_rest_delta',rest,None)):
        q,k=max(values,default=(0.,None))
        d[key]=q;d[key+'_bone']=k
        if eps:flag(d,q<=eps,key)
    d['min_det']=min(det,default=(0.,None))[0]; d['max_det']=max(det,default=(0.,None))[0]
    flag(d,d['min_det']>.9999 and d['max_det']<1.0001,'nonrigid_transform')
    d['in_rest']=d['max_rest_delta']<2e-6
    return finish(d)

def structure(rig,body):
    d=dict(issues=[],spec_sha256=hashlib.sha256(SPECPATH.read_bytes()).hexdigest(),
           bones=len(rig.data.bones),deform=sum(int(b.use_deform) for b in rig.data.bones),
           missing=sorted(set(SPEC)-set(rig.data.bones.keys())),
           extra=sorted(set(rig.data.bones.keys())-set(SPEC)),roots=[],
           invalid_constraints=[],constraints=[],cycles=[],asymmetry=[],spec_mismatch=[])
    centers=[]; axes=[]; rolls=[]; joints=[]; det=[]; orth=[]
    graph={}
    for b in rig.data.bones:
        k=b.name; par=b.parent.name if b.parent else None
        graph[k]=[par] if par else []
        if not par:d['roots'].append(k)
        if k.endswith(('.L','.R')):
            mirror=k[:-1]+('R' if k[-1]=='L' else 'L')
            m=rig.data.bones.get(mirror)
            if not m or m.use_deform!=b.use_deform:d['asymmetry'].append(k)
        for c in rig.pose.bones[k].constraints:
            d['constraints'].append([k,c.type,c.name])
            if not c.is_valid:d['invalid_constraints'].append([k,c.name])
            if getattr(c,'target',None)==rig and getattr(c,'subtarget','') and not c.mute:
                graph[k].append(c.subtarget)
        if k not in SPEC:continue
        q=SPEC[k]; R=matrix(b.matrix_local)[:3,:3]
        if (par,b.use_deform,b.use_connect)!=(q['parent'],q['deform'],q['connected']):
            d['spec_mismatch'].append(k)
        centers.append((max(diff(q['head'],b.head_local),diff(q['tail'],b.tail_local)),k))
        axes.append((err(R.T-np.asarray(q['axes_xyz'])),k))
        z=R[:,2];z0=np.asarray(q['roll_axis'])
        rolls.append((float(np.degrees(np.arctan2(np.linalg.norm(np.cross(z,z0)),z@z0))),k))
        det.append((float(np.linalg.det(R)),k));orth.append((err(R.T@R-np.eye(3)),k))
        if q['marker']:joints.append((diff(J[q['marker']]['xyz'],b.head_local),k))
    visited=set()
    def dfs(k,path):
        if k in path:d['cycles'].append(path+[k]);return
        if k in visited:return
        for p in graph.get(k,[]):dfs(p,path+[k])
        visited.add(k)
    for k in graph:dfs(k,[])
    for a in ['missing','invalid_constraints','asymmetry','cycles','spec_mismatch']:
        flag(d,not d[a],a)
    flag(d,d['roots']==['world'],'root')
    d['marker_pivots']=len(joints)
    d['min_rest_det']=min(det,default=(0.,None))[0]
    flag(d,d['min_rest_det']>.9999,'rest_reflection')
    for name,values,tol in [('max_endpoint_BU',centers,2.e-6),('max_marker_BU',joints,2.e-6),
                             ('max_axis_component_error',axes,1.e-4),('max_orthogonality',orth,1.e-4),
                             ('max_z_axis_angle_deg',rolls,.006)]:
        val,k=max(values,default=(0,None));d[name]=val;d[name+'_bone']=k
        flag(d,val<=tol,name)
    d['dependency_scope']='Parent and direct in-rig constraint target subgraphs. No hidden dependency or driver certification.'
    d['pose_position']=rig.data.pose_position
    flag(d,d['pose_position']=='POSE','rest_only_mode')
    d['armature_modifiers']=[dict(name=m.name,correct_target=m.object==rig,
            preserve_volume=m.use_deform_preserve_volume,groups=m.use_vertex_groups,
            envelopes=m.use_bone_envelopes,render=m.show_render,viewport=m.show_viewport,
            mask=m.vertex_group)
            for m in body.modifiers if m.type=='ARMATURE']
    active=[m for m in d['armature_modifiers'] if m['render'] or m['viewport']]
    flag(d,len(active)==1 and all(m['correct_target'] and m['groups'] and not m['envelopes']
                                  and m['viewport'] and m['render'] and not m['mask'] for m in active),
         'armature_modifiers')
    d['body_parent']=body.parent.name if body.parent else None
    flag(d,not body.parent or body.parent_type!='BONE','double_transform_parent')
    for k,o in [('body',body),('rig',rig)]:
        d[k+'_matrix_world']=matrix(o.matrix_world).tolist()
        flag(d,err(matrix(o.matrix_world)-np.eye(4))<2.e-6,k+'_nonidentity')
    return finish(d)

def identity_check(m):
    d=dict(issues=[],hashes={'xyz':sig(xyz(m.vertices)),
                            'triangles':sig(field(m.loop_triangles,'vertices',3))},
           corner_indices=sig(field(m.loops,'vertex_index')),
           uv={a.name:sig(field(a.uv,'vector',2,'f')) for a in m.uv_layers},
           fields={k:sig(field(m.attributes[k].data,'value')) for k in N01['fields'] if k in m.attributes},
           nail_channels={k:sig(field(m.attributes[k].data,'vector',3,'f')) for k in N01['nail_channels'] if k in m.attributes},
           finger=sig(field(m.attributes['Fingertip detail'].data,'value',1,'f')) if 'Fingertip detail' in m.attributes else None,
           keys={},additional_keys=[])
    for k in ('hashes','corner_indices','uv','fields','nail_channels','finger'):
        flag(d,d[k]==N01[k],k)
    for key in m.shape_keys.key_blocks if m.shape_keys else []:
        k=key.name
        if k in N01['keys']:
            r=N01['keys'][k]
            d['keys'][k]=dict(full_hash=sig(xyz(key.data)),value=key.value,relative=key.relative_key.name)
            flag(d,all(r[n]==v for n,v in d['keys'][k].items()),k)
        else:
            d['additional_keys'].append(dict(name=k,value=key.value,mute=key.mute))
            flag(d,key.value==0 or key.mute,'nonzero_additional_key_'+k)
    flag(d,set(d['keys'])==set(N01['keys']),'missing_keys')
    return finish(d)

def _histq(hist,p,scale=1000):
    n=int(hist.sum())
    return float(np.searchsorted(hist.cumsum(),max(1,np.ceil(p*n)))/scale) if n else None

def continuity(m,off,groups,weights):
    edges=field(m.edges,'vertices',2)
    stats=np.zeros(6,'d');hist=np.zeros(1001,'uint32')
    rc=kernel().check_edges(len(m.vertices),len(edges),
        *[v.ctypes.data for v in (edges,off,groups,weights,stats,hist)])
    if rc:raise RuntimeError('edge scan '+str(rc))
    return dict(edges=len(edges),mean=float(stats[0]/len(edges)),max=float(stats[1]),
                max_edge_ids=edges[int(stats[2])].tolist(),over_025=int(stats[3]),
                over_050=int(stats[4]),over_099999=int(stats[5]),
                p95_floor=_histq(hist,.95),p99_floor=_histq(hist,.99),p999_floor=_histq(hist,.999),
                method='Half L1 distance of assigned deform weights on every polygon edge. Percentiles floor to 0.001.')

def _pack(rig,body):
    allowed={b.name for b in rig.data.bones if b.use_deform}
    names=[g.name for g in body.vertex_groups if g.name in allowed]
    lookup=[names.index(g.name) if g.name in allowed else -1 for g in body.vertex_groups]
    groups=array('I'); weights=array('f'); offsets=array('I',[0])
    invalid=ignored=0
    for v in body.data.vertices:
        for g in v.groups:
            i=lookup[g.group]
            if i<0:
                ignored+=1
            else:
                w=g.weight
                if 0<w<=1:
                    groups.append(i);weights.append(w)
                elif w!=0:
                    invalid+=1
        offsets.append(len(groups))
    return (names,np.frombuffer(offsets,np.uint32),np.frombuffer(groups,np.uint32),
            np.frombuffer(weights,np.float32),invalid,ignored)

def _digit_core(p,side):
    """Unique bone-tip proximity label. Ignores webbing and ambiguous positions."""
    label=np.zeros(len(p),'i1')
    ids=np.flatnonzero((p[:,2]<.549)&(p[:,1]*(1 if side=='L' else -1)>.17))
    if not len(ids):return label
    x=p[ids]
    dist2=np.empty((len(ids),5),'f')
    for j,d in enumerate(DIGITS):
        b=SPEC[d+'.03.'+side]
        a=np.asarray(b['head'],'f');v=np.asarray(b['tail'],'f')-a
        r=x-a
        t=np.clip(np.einsum('ij,j->i',r,v)/(v@v),.15,1.)
        delta=r-v*t[:,None]
        dist2[:,j]=np.einsum('ij,ij->i',delta,delta)
    pick=np.argmin(dist2,axis=1)
    small=np.partition(dist2,1,axis=1)[:,:2]
    safe=(small[:,0]<=.0045**2)&(small[:,1]>.0060**2)
    label[ids[safe]]=pick[safe]+1
    return label

def _zones(points,off,groups,weights,names):
    side=np.array([1 if n.endswith('.L') else -1 if n.endswith('.R') else 0 for n in names],'i1')
    stem=np.array([n.split('.')[0] for n in names])
    digit=np.array([1+DIGITS.index(k) if k in DIGITS else 0 for k in stem],'i1')
    arm=np.isin(stem,['upper_arm','forearm','twist','hand','palm',*DIGITS,'clavicle','scapula'])
    distal_arm=np.isin(stem,['forearm','twist','hand','palm',*DIGITS])
    legs=np.isin(stem,['thigh','shin','foot','ball','toes'])
    feet=np.isin(stem,['foot','ball','toes'])
    neck=np.isin(stem,['neck_lower','neck_upper','head'])
    hair=np.isin(stem,['hair','hair_tip'])
    thigh=stem=='thigh'
    keys=['opposite_side','lower_body_by_arm','waist_by_arm','torso_by_neck',
          'outside_hand_by_digit','hand_by_non_arm','upper_body_by_leg',
          'outside_foot_by_foot','skin_by_hair','multiple_digits','shared_hip_midline','outside_hip_band',
          'uncertain_digit_core','wrong_digit_core','hand_by_other_side']
    result={k:dict(vertices=0,ids=[]) for k in keys}
    digit_stats={}
    def record(k,ids):
        if not len(ids):return
        ids=np.unique(ids)
        bucket=result[k];bucket['vertices']+=len(ids)
        bucket['ids'].extend(ids[:max(0,8-len(bucket['ids']))].tolist())
    for start in range(0,len(points),100000):
        end=min(len(points),start+100000)
        p=points[start:end]
        vid=np.arange(start,end,dtype='i')
        idx=np.repeat(np.arange(len(p),dtype='i'),np.diff(off[start:end+1]).astype('i'))
        sel=slice(off[start],off[end]);g=groups[sel];w=weights[sel]
        a=vid[idx];y=p[idx,1];z=p[idx,2];ay=np.abs(y);s=side[g]
        handL=(a>=SPAN['handL']['v'][0])&(a<SPAN['handL']['v'][1])
        handR=(a>=SPAN['handR']['v'][0])&(a<SPAN['handR']['v'][1])
        # Outside the common pelvis transition there is no intentional side overlap.
        mid=thigh[g]&(ay<.039)&(z>.550)&(z<.722)
        both=np.zeros((len(p),2),dtype=bool)
        for col,sign in enumerate((1,-1)):
            both[idx[thigh[g]&(s==sign)],col]=True
        shared=both.all(1)
        band=(np.abs(p[:,1])<.039)&(p[:,2]>.550)&(p[:,2]<.722)
        record('shared_hip_midline',vid[shared&band])
        record('outside_hip_band',vid[shared&~band])
        record('opposite_side',a[(s*y<-.00001)&~mid])
        record('lower_body_by_arm',a[arm[g]&(z<.60)&(ay<.124)])
        record('waist_by_arm',a[arm[g]&(z>=.60)&(z<.776)&(ay<.100)])
        record('torso_by_neck',a[neck[g]&(z<.845)])
        record('outside_hand_by_digit',a[(digit[g]>0)&~(handL|handR)])
        record('hand_by_non_arm',a[(handL|handR)&~distal_arm[g]])
        record('hand_by_other_side',a[(handL&(s!=1))|(handR&(s!=-1))])
        record('upper_body_by_leg',a[legs[g]&((z>.756)|(ay>.129))])
        record('outside_foot_by_foot',a[feet[g]&(z>.161)])
        record('skin_by_hair',a[hair[g]])
        digits=np.zeros((len(p),6),dtype='f')
        np.add.at(digits,(idx,digit[g]),w)
        record('multiple_digits',vid[((digits[:,1:]>0).sum(1)>1)])
        for suffix in 'LR':
            lo,hi=SPAN['hand'+suffix]['v']
            if not (lo<end and hi>start):continue
            core=_digit_core(p,suffix)
            for j,k in enumerate(DIGITS,1):
                q=(core==j)&(vid>=lo)&(vid<hi)
                bucket=digit_stats.setdefault(k+'.'+suffix,dict(vertices=0,minimum_correct_weight=None,maximum_wrong_weight=0.))
                if not q.any():continue
                own=digits[q,j]
                other=digits[q,1:].sum(1)-own
                bucket['vertices']+=int(q.sum())
                bucket['minimum_correct_weight']=min(float(own.min()),bucket['minimum_correct_weight'] if bucket['minimum_correct_weight'] is not None else 1.)
                bucket['maximum_wrong_weight']=max(float(other.max()),bucket['maximum_wrong_weight'])
                record('uncertain_digit_core',vid[q][(own<.95)|(other>.01)])
                record('wrong_digit_core',vid[q][(other>.05)|(own<.5)])
    warnings={'multiple_digits','shared_hip_midline','uncertain_digit_core'}
    return dict(counts=result,distal=digit_stats,
                issues=[k for k in result if k not in warnings and result[k]['vertices']],
                warnings=sorted(k for k in warnings if result[k]['vertices']),
                method='Full rest coordinates, original point spans and N01 digit axes. Shared thigh band |Y|<.039 at .550<Z<.722. Distal cores within .0045 of terminal 85% of bone and farther than .006 from all other terminal segments. Audit flags wrong digit >.05 or own digit <.5 there. Mixed web weights are reported separately.')

def weights_check(rig,body):
    clear_cache()
    names,off,g,w,invalid,ignored=_pack(rig,body)
    counts=np.diff(off)
    n=len(counts)
    totals=np.zeros(n,'d')
    valid=counts>0
    if valid.any():totals[valid]=np.add.reduceat(w,off[:-1][valid].astype(np.intp),dtype=np.float64)
    error=np.abs(totals-1)
    indices=np.flatnonzero(error>2e-6)
    histogram=np.bincount(counts.astype('i'))
    use=np.bincount(g.astype('i',copy=False),minlength=len(names))
    d=dict(issues=[],vertices=n,assignments=len(g),ignored_non_deform=ignored,invalid_assignments=invalid,
           influence_histogram={str(k):int(c) for k,c in enumerate(histogram) if c},
           max_influences=int(counts.max()),unweighted=int((counts==0).sum()),
           max_sum_error=float(error.max()),mean_sum_error=float(error.mean()),
           p999_sum_error=float(np.quantile(error,.999)),outside_tolerance=len(indices),
           first_bad_ids=indices[:12].tolist(),tolerance=2.e-6,groups=dict(zip(names,use.tolist())),
           raw_csr_sha256=dict(offsets=sig(off),groups=sig(g),weights=sig(w)),order=names)
    del totals,indices,error,counts,valid
    for k in ['invalid_assignments','unweighted','outside_tolerance']:flag(d,not d[k],k)
    d['zones']=_zones(xyz(body.data.vertices),off,g,w,names)
    d['issues']+=d['zones']['issues']
    d['continuity']=continuity(body.data,off,g,w)
    if d['continuity']['over_099999']:d['issues'].append('disjoint_neighbor_weights')
    CACHE.update(names=names,offsets=off,groups=g,weights=w,rig_name=rig.name)
    return finish(d)

def audit(rig,body,identity=True):
    t=time.monotonic()
    d=dict(issues=[],structure=structure(rig,body),pose=pose(rig))
    if identity:d['identity']=identity_check(body.data)
    scenes=getattr(rig,'users_scene',())
    if len(scenes)==1:d['assembly']=assembly(rig,scenes[0])
    d['weights']=weights_check(rig,body)
    for k,v in d.items():
        if isinstance(v,dict) and not v['ok']:d['issues'].append(k)
    d['duration_s']=round(time.monotonic()-t,3)
    return finish(d)

def _angles(rig):
    # Rigid component of the deformation transform, normalized by SVD to avoid
    # amplification of Blender's binary32 rest-rotation noise on very short bones.
    result=[]
    for n in CACHE['names']:
        pb=rig.pose.bones[n]
        H=matrix(rig.matrix_world)
        R=(H@matrix(pb.matrix)@np.linalg.inv(matrix(pb.bone.matrix_local))@np.linalg.inv(H))[:3,:3]
        u,_,v=np.linalg.svd(R)
        R=u@v
        if np.linalg.det(R)<0:raise ValueError('reflected bone '+n)
        x,y,z=np.diag(R);t=x+y+z
        candidates=np.array([[1+t,R[2,1]-R[1,2],R[0,2]-R[2,0],R[1,0]-R[0,1]],
            [R[2,1]-R[1,2],1+x-y-z,R[0,1]+R[1,0],R[0,2]+R[2,0]],
            [R[0,2]-R[2,0],R[0,1]+R[1,0],1-x+y-z,R[1,2]+R[2,1]],
            [R[1,0]-R[0,1],R[0,2]+R[2,0],R[1,2]+R[2,1],1-x-y+z]])
        q=candidates[np.argmax(np.diag(candidates))]
        result.append(q/np.linalg.norm(q))
    return np.ascontiguousarray(result,'d')

def _frame(V0,V,F,rotations,stride,face_ids):
    start=time.monotonic()
    names=CACHE['names'];off=CACHE['offsets'];groups=CACHE['groups'];w=CACHE['weights']
    v0=np.ascontiguousarray(V0,'f');v=np.ascontiguousarray(V,'f');f=np.ascontiguousarray(F,'i')
    if v0.shape!=v.shape or v0.shape!=(len(off)-1,3) or f.ndim!=2 or f.shape[1]!=3:raise ValueError('V0, V, F dimensions')
    if not isinstance(stride,int) or not 1<=stride<=100000000:raise ValueError('invalid stride')
    ids=np.ascontiguousarray(face_ids,'i').reshape(-1) if face_ids is not None else None
    n=len(f) if ids is None else len(ids)
    if not n:raise ValueError('empty sample')
    stats=np.zeros((len(names)+1,18),'d')
    hist=np.zeros((3,2001),'uint32')
    samples=np.zeros(16,'uint32')
    rc=kernel().check_frame(len(v),len(f),*[a.ctypes.data for a in (v0,v,f,off,groups,w,rotations)],
       len(names),n,ids.ctypes.data if ids is not None else None,stride,stats.ctypes.data,hist.ctypes.data,samples.ctypes.data)
    if rc:raise RuntimeError('frame metrics '+str(rc))
    def metrics(row):
        q=dict(faces=int(row[0]),area_BU2=float(row[2]),area_ratio=float(row[2]/row[1]) if row[1] else None,
            degenerate_or_undefined=int(row[3]),opposed=int(row[4]),over60=int(row[5]),
            worst_normal_deg=float(np.degrees(np.arccos(np.clip(row[6],-1,1)))),
            worst_normal_face=int(row[7]),max_edge_ratio=float(row[8]),max_edge_face=int(row[9]),
            min_edge_ratio=float(row[10]),min_edge_face=int(row[11]),faces_stretch_gt_1p5=int(row[12]),
            faces_compress_lt_0p5=int(row[13]),area_gt_1p5=int(row[14]),area_lt_0p5=int(row[15]))
        if row[3]:q['last_degenerate_or_undefined_face']=int(row[17])
        return q
    d=metrics(stats[0])
    for k,p in [('p01_min_edge_ratio',.01),('p99_max_edge_ratio',.99),('p99_one_minus_cosine',.99)]:
        d[k]=_histq(hist[0 if k.startswith('p01') else 1 if 'edge' in k else 2],p)
    d.update(input_faces=len(f),stride=stride,selection_count=n,custom_selection=ids is not None,
             full=ids is None and stride==1,opposed_face_samples=samples[:d['opposed']].tolist(),
             duration_s=round(time.monotonic()-start,4),
             method='Each actual triangle vs same rest triplet. Hemisphere-aligned weighted rigid rotations from its three vertices transport the rest normal. Opposed marks >90 degree residual for review. Shape keys, nonrigid corrections and weight gradients contribute residuals. Region = strongest group of first vertex. Edge percentile floors in 0.001 bins, capped at 2.',
             by_group={k:metrics(row) for k,row in zip(names,stats[1:]) if row[0]})
    return d

def frame_metrics(rig,V0,V,F,stride=1,face_ids=None):
    """Call audit() once on the reopened rig before any frame, in the same module instance."""
    if CACHE.get('rig_name')!=rig.name:raise RuntimeError('Run audit(rig,body) or weights_check(rig,body) first')
    return _frame(V0,V,F,_angles(rig),stride,face_ids)

def assembly(rig,scene):
    """Check the static attachment graph. Source collections may be globally hidden."""
    d=dict(issues=[],proxies={},rigid=[],skinned=[],layers=[v.name for v in scene.view_layers],
           bound={},marker_issues=[],animated_markers=[],link_issues=[])
    expected=read(HERE.parent/'02/bindings.json')['proxies']
    markers={};links={};proxies={}
    flag(d,len([o for o in scene.objects if o.type=='ARMATURE'])==1,'armature_count')
    def active(o):
        return [m for m in getattr(o,'modifiers',()) if m.type=='ARMATURE' and (m.show_viewport or m.show_render)]
    def child_of(o):
        return [c for c in o.constraints if c.type=='CHILD_OF' and c.target==rig and c.influence>0 and not c.mute]
    def bind_valid(o,mods):
        return len(mods)==1 and mods[0].object==rig and mods[0].use_vertex_groups and not mods[0].use_bone_envelopes and not mods[0].vertex_group
    for obj in scene.objects:
        kind=obj.get('E01_kind')
        if kind in ('marker','link','proxy'):
            key=obj.get('E01_key')
            table=dict(marker=markers,link=links,proxy=proxies)[kind]
            flag(d,key not in table,'duplicate_'+kind+'_'+str(key))
            table[key]=obj
        elif obj.get('E03_binder') and obj.type=='MESH':
            role=obj['E03_binder']
            mods=active(obj)
            status=bind_valid(obj,mods) and not child_of(obj) and obj.parent_type!='BONE'
            d['bound'][role]=dict(name=obj.name,valid=status,modifiers=[m.name for m in mods],
                parent=obj.parent.name if obj.parent else None,groups=len(obj.vertex_groups),vertices=len(obj.data.vertices))
            flag(d,status,'binding_'+role)
    d['marker_count']=len(markers);d['link_count']=len(links);d['proxy_count']=len(proxies)
    flag(d,set(markers)==set(J),'markers')
    flag(d,set(links)=={k for k,v in J.items() if v['parent']},'links')
    flag(d,set(proxies)==set(expected),'proxy_keys')
    for key,obj in markers.items():
        if key not in J: continue
        if obj.parent!=markers.get(J[key]['parent']):d['marker_issues'].append(key)
        if obj.constraints or obj.animation_data or obj.parent_type=='BONE':d['animated_markers'].append(key)
    for key,obj in links.items():
        if key in J and obj.parent!=markers.get(J[key]['parent']):d['link_issues'].append(key)
    flag(d,not d['marker_issues'] and not d['link_issues'],'static_hierarchy')
    for key,obj in proxies.items():
        mods=active(obj);rigid=child_of(obj)
        kind='none_or_double'
        if len(rigid)==1 and not mods and rigid[0].subtarget==expected.get(key):
            kind='child_of';d['rigid'].append(key)
        if bind_valid(obj,mods) and not rigid and len(obj.vertex_groups):
            kind='armature';d['skinned'].append(key)
        d['proxies'][key]=dict(follow=kind,groups=list(obj.vertex_groups.keys()),
           active_armature=len(mods),active_child_of=[c.subtarget for c in rigid])
        flag(d,kind!='none_or_double','proxy_'+key)
    expected_roles={'body','head','shirt','shorts','gloveL','gloveR','cuff'}|{'shoe'+s+str(i) for s in 'LR' for i in range(8)}
    d['missing_bindings']=sorted(expected_roles-set(d['bound']))
    flag(d,not d['missing_bindings'],'missing_bindings')
    d['scope']='Attachment graph only. Hidden collections may have stale matrix_world. Skin/proxy containment requires evaluated geometry.'
    return finish(d)

def keyspace(body,V0):
    """Coordinates of active relative keys before DQ. Only unmasked, Basis-relative
    keys are supported. Body in E03 has an identity matrix. V0 is never modified.
    Use the returned value as the reference to frame_metrics on grip poses.
    """
    keys=body.data.shape_keys
    if not keys:return V0
    if not keys.use_relative or err(matrix(body.matrix_world)-np.eye(4))>2e-6:
        raise ValueError('keyspace expects relative keys on a world-aligned body')
    active=[k for k in keys.key_blocks if k!=keys.reference_key and not k.mute and k.value!=0.]
    if not active:return V0
    out=np.asarray(V0,dtype='f').copy()
    for k in active:
        if k.relative_key!=keys.reference_key or k.vertex_group:
            raise ValueError('masked or chained shape key: '+k.name)
        points=xyz(k.data)
        points-=V0;points*=k.value;out+=points
    return out

def timeline(rig,scene):
    """Compare native Blender fcurve samples with FK design channels at every
    authored frame. No frame changes and no evaluation. Hand-key and accessory
    controls checked separately from transforms and from actual mesh contacts.
    """
    folder=HERE.parents[1]/'records'
    rows=read(folder/'poses.json')
    states=read(folder/'states.json')
    frames=np.array(sorted(map(int,states)),'i')
    sequence=[states[str(i)] for i in frames]
    d=dict(issues=[],scope='All authored F-Curve keyframes vs serialized controls. No scene evaluation, interpolation samples or geometry in this check.',
           states_sha256=hashlib.sha256((folder/'states.json').read_bytes()).hexdigest(),
           frames=len(frames),rows=len(rows),channels=0,keyframes=0,
           first=int(frames[0]),last=int(frames[-1]),active_actions={},missing_curves=[],
           bad_frames=[],invalid_curves=[],not_constant=[],differing_curves=[],
           uncovered_curves=[],missing_objects=[],missing_markers=[],camera_markers=[],
           max_rotation_component_error=0.,max_numeric_error=0.,bad_grip_frames=[])
    markers={m.frame:m for m in scene.timeline_markers}
    d['camera_markers']=[m.frame for m in scene.timeline_markers if m.camera]
    for row in rows:
        slots=[row['frames']['target']]
        if 'main' in row:slots.append(row['main'])
        for frame in slots:
            if frame not in markers or not markers[frame].name.startswith(row['id']):
                d['missing_markers'].append([row['id'],frame])
    flag(d,scene.frame_start==d['first'] and scene.frame_end==d['last'],'scene_range')
    def curves(o,label):
        if o is None:
            d['missing_objects'].append(label);return {}
        anim=o.animation_data
        action=anim.action if anim else None
        if not action or not anim.action_slot:
            d['missing_objects'].append(label+' missing action or slot'); return {}
        d['active_actions'][label]=action.name
        collected={}
        for layer in action.layers:
            for strip in layer.strips:
                if strip.type!='KEYFRAME':continue
                bag=strip.channelbag(anim.action_slot,ensure=False)
                if not bag:continue
                for c in bag.fcurves:
                    key=(c.data_path,c.array_index)
                    name=label+' / '+c.data_path+'['+str(c.array_index)+']'
                    d['channels']+=1;d['keyframes']+=len(c.keyframe_points)
                    if key in collected or c.mute or len(c.modifiers)>0 or not c.is_valid:
                        d['invalid_curves'].append(name)
                    xy=field(c.keyframe_points,'co',2,'f')
                    if not np.array_equal(xy[:,0],frames):
                        d['bad_frames'].append(name)
                        continue
                    if any(p.interpolation!='CONSTANT' for p in c.keyframe_points):
                        d['not_constant'].append(name)
                    collected[key]=xy[:,1]
        return collected
    def compare(data,path,columns,label,quats=False):
        cols=np.asarray(columns,dtype='d')
        if cols.ndim==1:cols=cols[:,None]
        got=[]
        for j in range(cols.shape[1]):
            observed=data.pop((path,j),None)
            if observed is None:
                d['missing_curves'].append([label,path,j])
            else:got.append(observed)
        if len(got)!=cols.shape[1]:return
        m=np.stack(got,axis=1)
        diff=np.max(np.abs(m-cols),axis=1)
        if quats:diff=np.minimum(diff,np.max(np.abs(m+cols),axis=1))
        key='max_rotation_component_error' if quats else 'max_numeric_error'
        d[key]=max(d[key],float(np.max(diff)))
        if np.max(diff)>(2.e-5 if quats else 2.e-6) or not np.isfinite(diff).all():
            d['differing_curves'].append([label,path,int(frames[np.argmax(diff)]),float(diff.max())])
    def extras(data,label):
        for path,k in data:d['uncovered_curves'].append([label,path,k])
    raw=curves(rig,'rig')
    names=sorted(set().union(*(s['q'] for s in sequence)))
    for name in names:
        q=np.array([s['q'].get(name,[1.,0.,0.,0.]) for s in sequence])
        # Local xyz vector as a change of basis, sign-invariant for quaternion pairs.
        R=np.asarray(SPEC[name]['axes_xyz']).T
        q[:,1:]=q[:,1:]@R
        compare(raw,'pose.bones["'+name+'"].rotation_quaternion',q,'rig',True)
    compare(raw,'pose.bones["root"].location',[s['root'] for s in sequence],'rig')
    extras(raw,'rig')
    d['keyed_bones']=len(names)
    objects={o['E03_binder']:o for o in scene.objects if o.get('E03_binder')}
    for key,keys in [('body',('rod','E03 · rod.R')),('gloveL',('rod',)),('gloveR',('E03 · rod.R',))]:
        o=objects.get(key)
        label=key+' keys'
        keydata=o.data.shape_keys if o else None
        raw=curves(keydata,label)
        for k in keys:
            values=[float(s.get('pole')=='both' or (s.get('pole')=='left' and k=='rod')) for s in sequence]
            compare(raw,'key_blocks["'+k+'"].value',values,label)
        extras(raw,label)
    for mode,prefix in [('left','E01 | Grip'),('both','E03 | 验证杆')]:
        objects[mode]=next((o for o in scene.objects if o.name.startswith(prefix)),None)
    for key,mode in [('gloveL','glove'),('gloveR','glove'),('cuff','cuff'),('left','left'),('both','both')]:
        raw=curves(objects.get(key),key)
        hidden=[int(not (s[mode] if mode in ('glove','cuff') else s.get('pole')==mode)) for s in sequence]
        for p in ('hide_viewport','hide_render'):compare(raw,p,hidden,key)
        if key=='both':
            loc=[s.get('rod_center',([.242,0,1.129] if s['id']=='P08' else [.304,0,.815])) for s in sequence]
            compare(raw,'location',loc,key)
        extras(raw,key)
    for i,s in enumerate(sequence):
        if s['pole'] and any(SPEC[n]['group']=='hand' and (s['pole']=='both' or n.endswith('.L')) for n in s['q']):
            d['bad_grip_frames'].append(int(frames[i]))
    for key in ('missing_curves','bad_frames','invalid_curves','not_constant','differing_curves',
                'uncovered_curves','missing_objects','missing_markers','camera_markers','bad_grip_frames'):
        flag(d,not d[key],key)
    return finish(d)
