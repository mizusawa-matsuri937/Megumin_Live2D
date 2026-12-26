"""Re-evaluate final E03 local weights and candidate controls on the N01 extracts."""
from trials import (Path,D,SRC,BASE,sys,time,hashlib,resource,np,json,legs,read,warp,
    motion,kernel,compare,first,step,normals,edges,region,Rotation)
from collections import Counter
prefix=''
if __name__=='__main__' and '--v2' in sys.argv:
    import legs_v2 as legs
    prefix='v2_'
if __name__=='__main__' and '--c2' in sys.argv:
    import c2_legs as legs
    prefix='c2_'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def describes(q):
    return np.quantile(q,[0,.01,.5,.99,1]).tolist()

def surface(key):
    p,f,vi,fi=read(key)
    W=legs.bilateral(p)
    x,y,z=p.T
    wt=np.column_stack(list(W.values()))
    total=wt.sum(1)
    near=(W['thigh.L']>0)&(W['thigh.R']>0)
    allowed=(abs(y)<.039)&(z>.550)&(z<.722)
    leak=((W['shin.L']>0)&(y<0))|((W['shin.R']>0)&(y>0))|(((W['thigh.L']>0)&(y<0))|((W['thigh.R']>0)&(y>0)))&~allowed
    assert not leak.any() and np.allclose(total,1) and wt.min()>=0
    e,_=edges(f)
    N,A=normals(p,f)
    L=np.linalg.norm(p[e[:,1]]-p[e[:,0]],axis=1)
    # Same unordered edge -> list of oriented adjacent face IDs.
    E=np.sort(np.vstack([f[:,[0,1]],f[:,[1,2]],f[:,[2,0]]]),1)
    order=np.argsort(len(p)*E[:,0]+E[:,1])
    shared=(E[order][:-1]==E[order][1:]).all(1)
    a,b=order[:-1][shared]%len(f),order[1:][shared]%len(f)
    def rate(v,r,sign):
        nn,B=normals(v,f)
        ref=Rotation.from_quat(r[f].mean(1)).apply(N)
        dot=(nn*ref).sum(1)
        dihedrals=np.degrees(np.arccos(np.clip((nn[a]*nn[b]).sum(1),-1,1)))
        length=np.linalg.norm(v[e[:,1]]-v[e[:,0]],axis=1)/L
        j=int(length.argmax())
        displacement=np.linalg.norm(v-p,axis=1)
        out=dict(max_BU=float(displacement.max()),mean_BU=float(displacement.mean()),p999_BU=float(np.quantile(displacement,.999)),
            local_normal_min_dot=float(dot.min()),local_normal_negative=int(np.sum(dot<0)),degenerate_1e_14_BU2=int((B<2e-14).sum()),
            dihedral_degrees=describes(dihedrals),edge_ratio=describes(length),area_ratio=describes(B/A),
            largest_edge_source_ids=vi[e[j]].tolist(),edges_above_2_5=int(sum(length>2.5)),
            sharpest_pair_source_faces=fi[[a[dihedrals.argmax()],b[dihedrals.argmax()]]].tolist())
        if sign:
            still=y*sign<0
            out['stationary_leg_max_BU']=float(np.max(displacement[still&(z<=.55)],initial=0))
            out['shared_saddle_on_stationary_side_max_BU']=float(np.max(displacement[still&allowed],initial=0))
        return out
    info=dict(file='../../work/'+key+'.npz',sha256=sha(SRC/(key+'.npz')),vertices=len(p),triangles=len(f),groups=list(W),
         influences={int(k):int(v) for k,v in Counter((wt>0).sum(1)).items()},max_sum_error=float(np.max(abs(total-1))),
         weight_min=float(wt.min()),weight_max=float(wt.max()),zero_weight_vertices=int(np.sum(total==0)),
         shared_saddle_count=int(near.sum()),shared_bounds_BU=[p[near].min(0).tolist(),p[near].max(0).tolist()],
         wrong_side_outside_saddle=int(leak.sum()),max_single_group_delta_per_edge=float(np.max(abs(wt[e[:,0]]-wt[e[:,1]]))))
    return p,f,vi,fi,W,rate,info

def main():
    begin=time.monotonic()
    Mesh=kernel()
    p,f,vi,fi,w,brate,bi=surface('legs');c,t,ci,ti,g,srate,si=surface('shorts_eval')
    hip=region(p,f,.474,.746)
    knee=region(p,f,.246,.486,True)
    trial=dict(hip_L_30=(30,),hip_L_60=(60,),hip_L_90=(90,),hip_R_90=(0,0,0,90),
          abduction_L_25=(0,0,25),abduction_R_25=(0,0,0,0,0,25),extension_L_20=(-20,),
          stride=(36,18,0,-25,24),sit=(90,90,0,90,90),squat=(26,46,0,26,46),
          raised_L=(55,76),raised_R=(0,0,0,55,76),support_R=(12,80),
          knee_L_15=(0,15),knee_L_30=(0,30),knee_L_60=(0,60),knee_L_90=(0,90),
          knee_L_120=(0,120),knee_R_120=(0,0,0,0,120))
    j=json.loads((BASE/'E02-neck/records/joints.json').read_text())['joints']
    spec=json.loads((D.parent/'02/bones.json').read_text())
    assert all(np.allclose(b['head'],j[('hip.' if b['name'].startswith('thigh.') else 'knee.')+b['name'][-1]]['xyz'])for b in spec if b['name'].startswith(('thigh.','shin.')))
    data=dict(source=bi,shorts=si,source_bones_sha256=sha(D.parent/'02/bones.json'),source_weights_sha256=sha(Path(legs.__file__)),
        orientation='world XYZ BU, hip flexion about -Y, knee flexion about +Y, abduction L about +X and R about -X',
        order=['hip.L','knee.L','abduction.L','hip.R','knee.R','abduction.R'],
        scope='Local numerical DQ of N01 body region 3/4/15/16/17/25/26/27 and evaluated shorts. No other objects or global placement. Reference normals rotate by blended local quaternion. Shared-vertex face pairs excluded from BVH self tests.',
        quantiles=[0,.01,.5,.99,1],caps_BU={'hip':[.474,.746],'knee.L':[.246,.486]},
        poses={})
    errors=[]
    for label,args in trial.items():
        full=np.zeros(6)
        full[:len(args)]=args
        sign=1 if not full[3:].any() else -1 if not full[:3].any() else 0
        stress=max(abs(full))>=90
        check=[0.,.25,.5,.75,1.,0.] if stress else [0.,.5,1.,0.]
        rows=[]
        for alpha in check:
            m=motion(*(full*alpha))
            v,r=warp(p,w,m);q,u=warp(c,g,m)
            B,S=Mesh(v,f),Mesh(q,t)
            selfB=B.check(B,ignore_shared=True,overlap_only=True)
            selfS=S.check(S,ignore_shared=True,overlap_only=True)
            bc=B.check(S)
            if 'face_ids' in bc:
                a,b=bc['face_ids'];bc['global_face_ids']=[int(fi[a]),int(ti[b])]
            bb,ss=brate(v,r,sign),srate(q,u,sign)
            rows.append(dict(t=alpha,body=bb,shorts=ss,hip=hip(v,r),knee_L=knee(v,r),body_self=selfB,shorts_self=selfS,body_to_shorts=bc))
            for k,vv in [('body',bb),('shorts',ss)]:
                for field in ['local_normal_negative','degenerate_1e_14_BU2','stationary_leg_max_BU']:
                    if vv.get(field,0)>1e-10:errors.append([label,alpha,k,field,vv[field]])
                if alpha==0 and vv['max_BU']>1e-12:errors.append([label,alpha,k,'rest',vv['max_BU']])
            if selfB['contacts']+selfS['contacts']+bc['contacts']:errors.append([label,alpha,'contacts',selfB['contacts'],selfS['contacts'],bc['contacts']])
        data['poses'][label]=dict(target_degrees=full.tolist(),stress=bool(stress),rows=rows)
        print(label,len(rows),'B/S/W',rows[-2]['body_self']['contacts'],rows[-2]['shorts_self']['contacts'],
              rows[-2]['body_to_shorts']['contacts'],'checks flagged',len(errors),flush=True)
    allrows=[s for mode in data['poses'].values() for s in mode['rows']]
    data['summary']=dict(probes=len(trial),sample_count=len(allrows),nonzero_samples=sum(r['t']!=0.0 for r in allrows),
        return_samples=len(trial),minimum_clearance_BU=min(s['body_to_shorts'].get('distance_BU',0)for s in allrows),
        maximum_rest_error_BU=max(r[k]['max_BU']for r in allrows for k in ['body','shorts']if r['t']==0),
        maximum_still_leg_error_BU=max(r[k].get('stationary_leg_max_BU',0)for r in allrows for k in ['body','shorts']),
        max_worst_edge_ratio=max(r[k]['edge_ratio'][-1]for r in allrows for k in ['body','shorts']),
        max_dihedral_body_deg=max(r['body']['dihedral_degrees'][-1]for r in allrows),
        max_dihedral_shorts_deg=max(r['shorts']['dihedral_degrees'][-1]for r in allrows),
        peak_process_MiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1048576.0,
        seconds=time.monotonic()-begin,flags=errors)
    (D/(prefix+'qa.json')).write_text(json.dumps(data,indent=1,allow_nan=False)+'\n')
    print(data['summary'],flush=True)
    candidates=dict(hip_L_90=(90,),knee_L_120=(0,120),sit=(90,90,0,90,90),stride=(36,18,0,-25,24))
    variants=dict(A_narrow_LBS=(step,True),B_strict_DQ=(lambda p:first(p,True),False),
         C_initial_DQ=(first,False),D_final_LBS=(legs.bilateral,True),E_final_DQ=(legs.bilateral,False))
    results=compare(candidates,variants)
    (D/(prefix+'comparison.json')).write_text(json.dumps(results,indent=1,allow_nan=False)+'\n')
if __name__=='__main__':main()
