"""Independent local DQ trials, using N01 vertex and triangle numbers and moving frames."""
from head import *
from probe import v0 as nv, f as nf
import time

@lru_cache(None)
def ring_data():
    shots=json.loads((B/'E02/records/shots.json').read_text())
    views=['r90','r120','l120','l90']
    # Rearward screen-space vectors of the actual N01 cameras.
    d=np.array([shots[k]['m'] for k in views])[:,:3,0]
    d[:2]*=-1
    z=np.arange(926.,952.01,.125)/1000.
    e=nf[:,[[0,1],[1,2],[2,0]]].reshape(-1,2)
    a,b=e.T
    zj=nv[:,2]
    parts=[]
    for t in z:
        i=np.where((zj[a]<t)&(zj[b]>=t))[0]
        x,y=e[i].T
        w=(t-zj[x])/(zj[y]-zj[x])
        parts.append(np.stack([x,y,w],axis=1))
    starts=np.cumsum([0]+[len(k) for k in parts])
    records=np.concatenate(parts)
    return z,d,views,starts[:-1],records[:,:2].astype(int),records[:,2,None]

def contour(pos):
    z,d,views,starts,e,s=ring_data()
    v=(1.-s)*pos[e[:,0]]+s*pos[e[:,1]]
    pro=v@d.T
    # Follow the material ring, with screen-space extremal height of the rear contour.
    val=np.maximum.reduceat(pro,starts,axis=0)
    centers=.5*(np.maximum.reduceat(v,starts,0)+np.minimum.reduceat(v,starts,0))
    records={}
    for j,k in enumerate(views):
        # At the silhouette extremum, use projected depth and actual Z of that point.
        indices=np.maximum.reduceat(np.where(pro[:,j]==np.repeat(val[:,j],np.diff(np.r_[starts,len(v)])),np.arange(len(v)),-1),starts)
        ht=v[indices,2]
        t=np.rad2deg(np.arctan2(val[8:,j]-val[:-8,j],ht[8:]-ht[:-8]))
        delta=abs(t[8:]-t[:-8])
        # A new support vertex can change the sampled height in a tilted ring.
        # Also compute a registration on the mean centerline, with no silhouette-index jumps.
        a=np.rad2deg(np.arctan2(val[8:,j]-val[:-8,j],centers[8:,2]-centers[:-8,2]))
        mask=(z[8:-8]>=.929)&(z[8:-8]<=.943)
        records[k]=dict(centerline_turn_deg=float(np.max(abs(a[8:]-a[:-8])[mask])),
                        material_tip_turn_deg=float(np.max(delta[mask])))
    return records

def fixangles(h): return {k:q.tolist() for k,q in h.items()}

def sample(m,h,*,stress=True,compare=False):
    V,F=fixture('body')
    SV,SF=fixture('shirt')
    v=dual(V,np.stack(list(neck.weights(V).values()),1),m)
    sv=dual(SV,np.stack(list(neck.weights(SV).values()),1),m)
    M=mesh_class()
    body=M(v,F)
    shirt=M(sv,SF)
    skull,*_=static()
    result=head_check(m[-1],v,F,sv,SF)
    cv=np.stack(list(neck.weights(nv).values()),1)
    dv=dual(nv,cv,m)
    patch=M(dv,nf)
    result['neck_detail']=dict(self_contacts=patch.check(patch,ignore_shared=True,overlap_only=True)['contacts'],
                    surface=check(dv,nf,nv,m,cv),collar_gap=patch.check(shirt),contour=contour(dv))
    result['locks']={}
    trees=[]
    for side in 'LR':
        u,f,mt=bent(side,m[-1],h)
        x=M(u,f)
        trees.append(x)
        report=dict(shirt=x.check(shirt),body=x.check(body),skull=lock_check(side,m[-1],h,skull))
        if stress:
            v0,_,_,_,w,_=lock(side)
            report['surface']=check(u,f,v0,mt,w)
            report['self_contacts']=x.check(x,ignore_shared=True,overlap_only=True)['contacts']
        if compare:
            v0,*_=lock(side)
            old=M(transform(m[-1],v0),f)
            report['rigid_shirt']=old.check(shirt)
            report['rigid_body']=old.check(body)
        result['locks'][side]=report
    result['left_to_right_locks']=trees[0].check(trees[1])
    return result

def motions():
    for deg in [15,30,45]:
        for sign in [1,-1]:yield (0,0,deg*sign)
    for deg in [10,20,30,-10,-20]:yield (0,deg,0)
    for deg in [10,20,-10,-20]:yield (deg,0,0)
    for deg in [20,-20,30,-30]:yield (0,10,deg)

def issues(r):
    problems=[]
    if not r['seam']['single_loop'] or r['contacts_body']!=1324: problems.append('seam')
    if r['shirt']['contacts']: problems.append('head shirt')
    if r['left_to_right_locks']['contacts']: problems.append('opposing locks')
    n=r['neck_detail']
    if n['collar_gap']['contacts'] or n['self_contacts'] or n['surface']['nonpositive_normal_dots']:problems.append('neck')
    for s,l in r['locks'].items():
        for k in ['body','shirt','skull']:
            if l[k]['contacts']:problems.append(s+' '+k)
        if l.get('self_contacts',0):problems.append(s+' self')
        if l.get('surface',{}).get('nonpositive_normal_dots',0):problems.append(s+' normal')
    return problems

def run():
    tic=time.monotonic()
    record=dict(study='Numerical DQ prediction on N01 local patches. head: Z < 1.004, body: Z > 0.737, shirt: subdivision 2. No Blender invocation.',poses={},paths=[])
    targets=list(motions())
    degrees=[(0,0,0)]
    def key(q):return '_'.join('%g'%x for x in q)
    for a in targets:
        arc=[tuple(np.array(a)*t) for t in ([0.,.25,.5,.75,1.,0.] if max(map(abs,a))>=30 or abs(a[0])>=20 else [0.,.5,1.,0.])]
        record['paths'].append(list(map(key,arc)))
        for b in arc:
            if b not in degrees: degrees.append(b)
    for a in degrees:
        label=key(a)
        m=matrices(a)
        h=neck.hair_angles(m[-1],np.eye(4),np.eye(4))
        r=sample(m,h,stress=True,compare=(a in targets or a==(0,0,0)))
        r.update(angles=list(a),hair_angles=fixangles(h),issues=issues(r))
        record['poses'][label]=r
        print(label, r['issues'],'seam',r['contacts_body'],'gap',*[round(r['locks'][k]['shirt']['distance_BU']*1000,3) for k in 'LR'],'turn',round(r['neck_detail']['contour']['r120']['centerline_turn_deg'],2),round(time.monotonic()-tic,1),flush=True)
    record['return_test']={}
    # Recompute identity after the complete pose sweep, then re-evaluate every local point.
    m=matrices((0.,0.,0.));h=neck.hair_angles(m[-1],np.eye(4),np.eye(4))
    for k in ['L','R','body','shirt']:
        if k in 'LR':v=lock(k)[0];q=bent(k,m[-1],h)[0]
        else:v=fixture(k)[0];q=dual(v,np.stack(list(neck.weights(v).values()),1),m)
        diff=np.linalg.norm(v-q,axis=1)
        record['return_test'][k]=dict(vertices=len(v),max_BU=diff.max(),mean_BU=diff.mean(),p99_BU=np.quantile(diff,.99))
    (HERE/'head-trials.json').write_text(json.dumps(record,indent=1,ensure_ascii=False,allow_nan=False)+'\n')

if __name__=='__main__':run()
