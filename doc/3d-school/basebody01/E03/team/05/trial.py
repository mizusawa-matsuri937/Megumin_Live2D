"""Recompute E03-05 N01 local results. Does not launch Blender or open any .blend."""
import argparse, gc, hashlib, resource
from arm_eval import *

def digest(x):
    return hashlib.sha256(np.ascontiguousarray(x)).hexdigest()

def save(path,record):
    (ROOT/path).write_text(json.dumps(record,indent=1,ensure_ascii=False,allow_nan=False)+'\n')

def stats(mesh,s):
    v,f,ids,fids=mesh
    w=np.column_stack(tuple(arm.weights(v,s).values()))
    corners=np.sum(w>0.,axis=1)
    return dict(points=len(v),triangles=len(f),ids_sha256=digest(ids),faces_sha256=digest(fids),
        position_sha256=digest(v.astype('f4')),weights_sha256=digest(w.astype('f4')),
        sum_abs_max=float(abs(w.sum(1)-1.).max()),influences={int(n):int((corners==n).sum()) for n in np.unique(corners)},
        unweighted=int((corners==0).sum()),minimum=float(w.min()),maximum=float(w.max()))

def baseline():
    return dict(input_sha256=json.loads((BASE/'CURRENT.json').read_text())['sha256'],
                arm_source_sha256=digest(np.frombuffer((ROOT/'arm.py').read_bytes(),dtype=np.uint8)),
                methodology="Local double precision FK reference on N01 triangles; see README.md",
                angles="Incremental degrees from A-pose: elbow, twist, wrist flexion, wrist deviation",
                sides={})

def detail(probe,s,cand,method,angles):
    p=probe.mesh[0]
    t=time.perf_counter()
    v,q=deform(p,s,angles,method=method,candidate=cand)
    timing=time.perf_counter()-t
    m=probe.measure(v,q)
    if not any(angles):
        m['rest_abs_max']=float(np.linalg.norm(v-p,axis=1).max())
    return dict(FK=angles,scheme=method+'-'+cand,deform_ms=timing*1.e3,**m)

def turns(s):
    sh,e,w,palm=map(np.asarray,arm.LANDMARKS[s][:4])
    U=arm.unit(e-sh)
    M=[]
    for angle in [-11.25,0,15,30,45,60,75,90,100,109,110,115,119,120,125,130]:
        P=rigid(w,s,(angle,),1)
        V=arm.unit(P-e)
        M.append(dict(elbow_FK=angle,actual_bend=float(np.degrees(np.arccos((U@V).clip(-1,1)))),
            length_error=float(abs(np.linalg.norm(w-e)-np.linalg.norm(P-e)))))
    return M

def small(data):
    result=baseline()
    for side in 'LR':
        elbow=section(data,side,lambda t,r,a,u:(t>-.085)&(t<.085))
        fore=section(data,side,lambda t,r,a,u:(a>.028)&(a<.138))
        working=result['sides'][side]=dict(flexion=turns(side))
        for name,mesh,axis in [('elbow',elbow,0),('forearm',fore,2)]:
            if name=='elbow':
                probe=Probe(mesh,side,axis)
            else:
                # Cap membership for a positive-only forearm segment, split at .083 BU.
                v,f,ids,fids=mesh
                b,shared=edge_map(f,len(v))
                cap_s=arm.project(v,side)[axis][b].mean(1)
                probe=Probe.__new__(Probe)
                probe.mesh,probe.side,probe.shared=mesh,side,shared
                probe.caps=[b[cap_s<.083].T,b[cap_s>=.083].T]
                assert all(len(a)>0 and np.array_equal(np.sort(a),np.sort(c)) for a,c in probe.caps)
                probe.V0=capped_volume(v,f,probe.caps)
                u,w,probe.area,probe.n=tri_frame(v,f)
                probe.E,probe.F,probe.G=dot(u,u),dot(u,w),dot(w,w)
            samples=[]
            for method,cand in [('LBS','A'),('DQ','A'),('DQ','B'),('LBS','C'),('DQ','C'),('DQ','D')]:
                if name=='elbow':
                    a=[(0,),(60,),(90,),(110,),(120,),(130,),(130,60),(130,-60)]
                    if method=='DQ' and cand in ('C','D'):
                        a=[(k['elbow_FK'],) for k in working['flexion']]+[(x,y) for x in (60,90,110,119,120,130) for y in (-60,-30,30,60)]+[(0,)]
                else:
                    a=[(0,k) for k in (0,-60,-30,30,60)]
                    if method=='DQ' and cand in ('C','D'):a+=[(k,j) for k in (45,90,109,119,120,130) for j in (-60,60)]+[(0,)]
                    if cand=='B': continue
                for angles in a:
                    samples.append(detail(probe,side,cand,method,angles))
            working[name]=dict(info=stats(mesh,side),volume_BU3=probe.V0,samples=samples)
            print(side,name,len(mesh[1]),len(samples),flush=True)
        # Compare disjoint patches inside the bend, without neighboring hinge skin.
        t0=arm.project(elbow[0],side)[0]
        fixed,moving=crop(elbow,t0<-.028),crop(elbow,t0>.028)
        working['elbow']['clearance']=[]
        for ang in [90,109,119,120,130]:
            for roll in (0,60,-60):
                def skin(m):
                    return Surface(deform(m[0],side,(ang,roll))[0],*m[1:])
                info=skin(fixed).check(skin(moving))
                working['elbow']['clearance'].append(dict(FK=[ang,roll],**info))
        save('joint.json',result)

def wrist(data):
    result=baseline()
    for side in 'LR':
        mesh=section(data,side,lambda t,r,a,u:(u>-.023)&(u<.017))
        probe=Probe(mesh,side,-1)
        working=result['sides'][side]=dict(info=stats(mesh,side),volume_BU3=probe.V0,samples=[])
        for method,cand in [('LBS','A'),('DQ','A'),('DQ','D')]:
            tests=[(0,60,25),(0,-60,-25)]
            if cand=='D':
                tests=[(0,), (0,30), (0,60), (0,-30), (0,-60)]
                tests.extend((0,0,k) for k in (-25,-12.5,12.5,25))
                tests.extend((0,0,0,k) for k in (-12,-6,6,12))
                tests.extend([(119,60,25),(119,-60,-25),(130,60,25,12),(130,-60,-25,-12),(0,)])
            for angles in tests:
                working['samples'].append(detail(probe,side,cand,method,angles))
                print(side,method,cand,angles,'cross',working['samples'][-1]['cross'],flush=True)
                save('carpal.json',result)
        del probe,mesh
        gc.collect()

def contacts(data):
    result=baseline()
    for side in 'LR':
        layer=section(data,side,lambda t,r,a,u:(u>-.102)&(u<.020))
        glove=section(load('glove'+side),side,lambda t,r,a,u:u<.021)
        working=result['sides'][side]=dict(skin=stats(layer,side),glove=stats(glove,side),samples=[])
        if side=='L':
            cuff=load('cuff')
            cuffskin=Surface(*cuff)
            working['cuff']=dict(points=len(cuff[0]),triangles=len(cuff[1]),follow='forearm.L')
        for a in [(0,), (0,-30), (0,-60), (0,30), (0,60), (0,0,-25), (0,0,25),
                  (0,0,0,-12), (0,0,0,12), (119,60,25), (119,-60,-25), (130,60,25,12), (130,-60,-25,-12)]:
            skin=Surface(deform(layer[0],side,a)[0],*layer[1:])
            mitten=Surface(deform(glove[0],side,a)[0],*glove[1:])
            r=dict(FK=a,glove_skin=mitten.check(skin))
            if side=='L':
                if a[0]: cuffskin=Surface(rigid(cuff[0],side,a,1),*cuff[1:])
                r.update(cuff_glove=cuffskin.check(mitten),cuff_skin=cuffskin.check(skin))
            print(side,a,r['glove_skin']['contacts'],r['glove_skin'].get('distance_BU'),flush=True)
            working['samples'].append(r)
            del skin,mitten
            save('accessories.json',result)
        del layer,glove
        gc.collect()

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('tests',nargs='*')
    opts=ap.parse_args()
    data=load('arms')
    for name in (opts.tests or ['small','wrist','contacts']):
        start=time.time()
        {'small':small,'wrist':wrist,'contacts':contacts}[name](data)
        print(name,'wall s',round(time.time()-start,3),'maxrss bytes',resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,flush=True)
