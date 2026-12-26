"""Independently reload both local atlas arrays. Validate actual packed float32 UVs."""
from solve import *
def filehash(path):
    with path.open('rb') as r:return hashlib.file_digest(r,'sha256').hexdigest()

def metric(v,t,q):
    sv=np.empty(len(t));area3=np.empty(len(t));area2=np.empty(len(t))
    for j in range(0,len(t),90000):
        f=t[j:j+90000].T;end=j+len(f[0])
        a,b,c=v[f].astype(float)
        x,y,z=q[f].astype(float)
        e=b-a;h=c-a
        base=np.linalg.norm(e,axis=1)
        pos=(e*h).sum(1)/base
        A=np.linalg.norm(np.cross(e,h),axis=1)
        i=(y-x)/base[:,None];k=((z-x)-i*pos[:,None])*(base/A)[:,None]
        sq=(i*i+k*k).sum(1)
        det=cross(i,k)
        sv[j:end]=(.5*sq+np.sqrt(np.maximum(0.,(.5*sq)**2-det**2)))/det
        area3[j:end]=.5*A
        area2[j:end]=.5*cross(y-x,z-x)
    ratios=area2/area3
    return dict(singular_value_ratio=stats(sv,5),texel_density_relative_to_mean=stats(np.sqrt(ratios*area3.sum()/area2.sum()),5),
             world_area_BU2=float(area3.sum()),area_final_tile=float(area2.sum()),positive_world=bool((area3>0).all()))
def check(lib,side,version=""):
    V,f,u,cut=raw(side)
    atlas=here/('atlas_'+version+side+'.npy')
    local=np.load(atlas)
    assert local.dtype==np.float32 and local.shape==(3750643,3,2)
    assert np.all(np.isfinite(local)) and 0<local.min() and local.max()<1
    if side=='L':
        ref=np.load(here/('atlas_'+version+'R.npy'))[:,[0,2,1]]
        ref[:,:,0]=np.float32(1)-ref[:,:,0]
        assert np.array_equal(local,ref)
    shift=np.array([.25 if side=='L' else .0,.0],'f')
    actual=local*np.float32(.25)+shift
    assert np.array_equal((actual-shift)*4.,local)
    _,source_idx,_,_,original_edge,orig=charts(lib,V,f,u)
    v,t,q,c,e,counts=charts(lib,V,f,actual)
    assert np.array_equal(source_idx,t) and np.array_equal(orig,counts) and np.array_equal(e,original_edge)
    B=border(t,e);del source_idx
    q=q/4096.
    fixed=np.rint((q-shift)*(4.*UNIT)).astype('i4')
    assert np.array_equal(fixed.astype(float)/(4.*UNIT)+shift,q)
    area2=area(fixed,t)
    assert np.all(area2>0)
    q32=q.astype('f')
    min32=1.
    for j in range(0,len(t),150000):
        a,b,d0=q32[t[j:j+150000].T]
        min32=min(min32,float(.5*cross(b-a,d0-a).min()))
    assert min32>0
    n,x=overlap(lib,t,fixed,c)
    assert not x.size and (n[2:]==0).all()
    w=np.zeros(2,'i')
    labels=np.empty(len(v),'i');labels[t]=c[:,None]
    lib.boundary_gap.argtypes=[i,p,p,p,p];lib.boundary_gap.restype=d
    g=lib.boundary_gap(len(B),*map(pointer,[B,q,labels,w]))
    assert g>0
    metrics=metric(v,t,q)
    print(side,'min gap at 4k',g*4096,'min area',min32,'boxes',n,'charts',counts,metrics,flush=True)
    return dict(path=atlas.name,sha256=filehash(atlas),shape=list(local.shape),dtype=str(local.dtype),
            scale=.25,offset=shift.tolist(),round_trip_float32_exact=True,original_seams_intact=True,
            uv_islands=int(counts[1]),uv_vertices=int(counts[0]),boundary_edges=len(B),
            range_packed=[q.min(0).tolist(),q.max(0).tolist()],min_signed_area_float32=min32,
            zero_or_reversed=0,triangle_bbox_pairs=int(n[0]),normal_adjacency=int(n[1]),
            forbidden_pairs=dict(same_chart_overlap=int(n[2]),same_chart_touch=int(n[3]),other_chart_overlap=int(n[4]),other_chart_touch=int(n[5])),
            closest_chart_gap_uv=g,gap_at_4096_final=g*4096,closest_chart_ids=labels[B[w,0]].tolist(),closest_edges_uv=q[B[w]].tolist(),
            **metrics)
if __name__=='__main__':
    lib=cc();start=time.monotonic()
    version='v2_' if '--v2' in sys.argv else ''
    result={s:check(lib,s,version) for s in ['R','L']}
    result['gap_between_hands_lower_bound_uv']=result['L']['range_packed'][0][0]-result['R']['range_packed'][1][0]
    assert result['gap_between_hands_lower_bound_uv']>0
    result['quantile_levels']=[0,.001,.01,.1,.5,.9,.99,.999,1]
    result['seconds']=round(time.monotonic()-start,3)
    result['peak_rss_MiB']=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1048576,2)
    path=here/(version+'verified.json')
    if path.exists():
        historical=json.loads(path.read_text())
        for key in ['R','L','gap_between_hands_lower_bound_uv','quantile_levels']:
            assert result[key]==historical[key],(key,'result differs from the recorded verification')
        print('Recheck matches the frozen evidence.')
    else:
        path.write_text(json.dumps(result,indent=2)+'\n')
    memory()
