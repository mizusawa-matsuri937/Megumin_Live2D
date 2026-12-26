"""Read Blender-evaluated local caches. Triangles use N01 original global IDs."""
from lab import *
from crown import delta as correction_delta
from evaluate_crown import gain
import hashlib, time
from functools import lru_cache

CANDIDATES={'A':shoulder.basic,'B':shoulder.analytic,'C':shoulder.weights,'D':shoulder.weights,'E':shoulder.weights}
requests=json.loads((HERE/'requests.json').read_text())

@lru_cache(None)
def data(side,key):
    d=surface(side)[0 if key=='skin' else 1]
    v,f=d['v'],d['f']
    full=np.load(E03/'work'/('shoulder.npz' if key=='skin' else 'shirt_eval.npz'))
    ix=np.searchsorted(full['ids'],d['ids'])
    assert np.array_equal(full['ids'][ix],d['ids'])
    assert np.array_equal(full['v'][ix],v)
    ed=np.sort(np.stack((f.ravel(),f[:,[1,2,0]].ravel()),1),axis=1)
    pairs,inv,cnt=np.unique(ed,axis=0,return_inverse=True,return_counts=True)
    seq=np.argsort(inv.ravel())//3
    j=np.cumsum(cnt)[cnt==2]
    adj=np.stack((seq[j-1],seq[j-2]),axis=1)
    return d,ix,pairs,adj

def to_unit(v):
    return v/np.maximum(length(v)[:,None],1e-30)
def close(v):
    return np.round(v,7).tolist()

def parameters(side,key):
    if key in ('start','rest'):return np.broadcast_to([0.,0.,0.,1.],(4,4)),np.zeros((4,3))
    k='side' if key.startswith('side') else 'front'
    return pose(side,k,float(key[len(k):]))

def hinge(q,f,adj):
    n=to_unit(normal(q,f))
    a,b=adj.T
    return np.rad2deg(np.arccos(np.clip((n[a]*n[b]).sum(1),-1.,1.)))

def section(v,f,point,axis):
    # Oriented triangle/plane intersection. Retain the closed loop closest
    # to the prescribed upper-arm axis. Ignore independent torso contours.
    h=(v-point)@axis
    g=f[(h[f].min(1)<0)&(h[f].max(1)>=0)]
    i,j=np.where((h[g]<0)!=(h[g[:,[1,2,0]]]<0))
    a=g[i,j];b=g[i,(j+1)%3]
    seg=(v[a]+(v[b]-v[a])*(h[a]/(h[a]-h[b]))[:,None]).reshape(-1,2,3)
    order=np.where(h[a[::2]]<0,0,1)
    A=seg[np.arange(len(seg)),order];B=seg[np.arange(len(seg)),1-order]
    # A radius mask is conservative only when no edge of the selected loop exits the disc.
    cut=.033
    keep=(length(A-point)<cut)&(length(B-point)<cut)
    if not keep.any():return None
    A=A[keep];B=B[keep]
    if length(np.sum(B-A,axis=0)[None])[0]>1.e-8:return None
    if len(np.unique(np.round(np.r_[A,B],8),axis=0))!=len(A):return None
    area=float(abs(np.sum(np.cross(A-point,B-point)@axis))*.5)
    if area<1.e-5:return None
    return area

def area_proxy(v,f,side,key):
    m=np.array(requests[key]['upper_arm.'+side])
    start=point('shoulder.'+side)
    axis=point('elbow.'+side)-start
    axis/=length(axis)
    base=m[:3,:3]@start+m[:3,3];axis=m[:3,:3]@axis
    return [section(v,f,base+t*axis,axis) for t in (.0663,.0783,.0903)]

def measures(side,key,case,kind,cache,Mesh):
    d,ix,ed,adj=data(side,kind)
    v,f=d['v'],d['f'];q=cache[kind][ix].astype(float)
    w=np.stack(list(CANDIDATES[case](v,side).values()),1)
    tr=parameters(side,key)
    points=v.copy()
    if case=='E':
        ids,displacement=correction_delta(v,side)
        points[ids]+=gain(tr,side)*displacement
    pred=deform(points,w,tr)
    delta=length(pred-q)
    r,_=dq(*tr,w[f].mean(1))
    n=r.apply(normal(v,f))
    m=normal(q,f)
    dots=(m*n).sum(1)/np.maximum(length(m)*length(n),1.e-24)
    a,b=ed.T
    ratio=length(q[b]-q[a])/length(v[b]-v[a])
    A=length(m)/length(n)
    obj=Mesh(q,f)
    hit,samps=obj.check(obj,ignore_shared=True,overlap_only=True,contact_cap=4)
    curv=hinge(q,f,adj)
    rest=hinge(v,f,adj)
    res=dict(vertices=len(q),triangles=len(f),unique_edges=len(ed),
        self_contacts=hit['contacts'],self_sample_ids=d['faces'][samps[:,:2].astype(int)].tolist(),
        min_normal_dot=dots.min(),opposed_in_DQ_frame=int((dots<=0).sum()),min_dot_id=int(d['faces'][dots.argmin()]),
        area_ratio=length(m).sum()/length(n).sum(),degenerate_count=int((length(m)<2e-14).sum()),
        face_ratio=close(np.quantile(A,[0,.01,.99,1])),edge_ratio=close(np.quantile(ratio,[0,.01,.99,1])),
        max_ratio_edge_ids=d['ids'][ed[ratio.argmax()]].tolist(),
        dihedral_change_deg=close(np.quantile(np.abs(curv-rest),[.5,.99,1])),
        max_weight_jump=np.abs(w[a]-w[b]).max(),
        distance_to_direct_DQ_BU=np.quantile(delta,[.5,.99,1]).tolist())
    if kind=='skin':
        res['shaft_sections_BU2']=area_proxy(q,f,side,key)
    return obj,res

def verify():
    Mesh=mesh_class()
    t0=time.perf_counter()
    out=[]
    for case in CANDIDATES:
        if len(sys.argv)>1 and case not in sys.argv[1:]:continue
        for key in requests:
            path=HERE/'cache'/(case+'_'+key+'.npz')
            if not path.exists():continue
            with np.load(path) as cache:
                for side in 'LR':
                    a,skin=measures(side,key,case,'skin',cache,Mesh)
                    b,shirt=measures(side,key,case,'shirt',cache,Mesh)
                    contact=a.check(b)
                    if 'face_ids' in contact:
                        contact['global_faces']=[int(data(side,k)[0]['faces'][i]) for i,k in zip(contact['face_ids'],['skin','shirt'])]
                    out.append(dict(case=case,key=key,side=side,skin=skin,shirt=shirt,contact=contact))
                    if side=='L': print(case,key,skin['self_contacts'],shirt['self_contacts'],contact['contacts'],round(contact.get('distance_BU',-1.),7),skin['edge_ratio'][-1],shirt['edge_ratio'][-1],skin['shaft_sections_BU2'],flush=True)
    inputs={k:hashlib.sha256((E03/'work'/(k+'.npz')).read_bytes()).hexdigest() for k in ['shoulder','shirt','shirt_eval']}
    if len(sys.argv)>1:
        out=[k for k in json.loads((HERE/'verification.json').read_text())['rows'] if k['case'] not in sys.argv[1:]]+out
    result=dict(inputs_sha256=inputs,measured_seconds=time.perf_counter()-t0,rows=out)
    (HERE/'verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=1,allow_nan=False)+'\n')
if __name__=='__main__':verify()
