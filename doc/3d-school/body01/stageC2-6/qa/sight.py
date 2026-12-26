"""C2-6 orthographic visibility samples for the four inherited host cross-segments."""
from audit import *
import subprocess,struct,csv,math
CAM=D.parent/'records/cameras.json'
NEAR,FAR=.001,12.
EPS=1.e-8
def rotation(x,y,z):
    c,s=np.cos,np.sin
    rx=np.array([[1,0,0],[0,c(x),-s(x)],[0,s(x),c(x)]])
    ry=np.array([[c(y),0,s(y)],[0,1,0],[-s(y),0,c(y)]])
    rz=np.array([[c(z),-s(z),0],[s(z),c(z),0],[0,0,1]])
    return rz@ry@rx

def camera_rows():
    cams=sorted(get(CAM).items(),key=lambda q:q[1]['frame'])
    assert len(cams)==30
    seg=get(D/'segments.json')
    assert seg['sha256']==meta['sha256']
    rows=[]
    for name,cam in cams:
        w,h=cam['px']
        scale=cam['ortho']/max(w,h)
        # Camera local +Z looks back from a sampled world point towards the observer.
        rot=rotation(*cam['euler']);eye=rot[:,2];location=np.array(cam['position'])
        for j,edge in enumerate(seg['segments']):
            a,b=np.array(edge['xyz'])
            for t in [.25,.50,.75]:
                pos=(1-t)*a+t*b
                u,v,z=rot.T@(pos-location)
                x=w*.5+u/scale;y=h*.5-v/scale
                inside=bool(0<=x<w and 0<=y<h and NEAR<=-z<=FAR)
                rec=dict(camera=name,label=cam['label'],frame=cam['frame'],segment=j,t=t,
                   excluded_host_faces=edge['faces'],xyz=pos.tolist(),toward_camera=eye.tolist(),
                   pixel_from_top_left=[float(x),float(y)],depth_BU=float(-z),in_frame=inside)
                rows.append(rec)
    return rows

def rays_hit_box(positions,dirs,distance,mesh):
    lo=np.zeros(len(positions));hi=distance-NEAR
    for k in range(3):
        p=positions[:,k];d=dirs[:,k]
        a=mesh['minimum'][k]-p-1.e-12;b=mesh['maximum'][k]-p+1.e-12
        # Camera angles on principal axes can have near-zero direction components.
        valid=np.abs(d)>1.e-15
        lo[~valid & ((a>0)|(b<0))]=np.inf
        t0=a[valid]/d[valid];t1=b[valid]/d[valid]
        lo[valid]=np.maximum(lo[valid],np.minimum(t0,t1))
        hi[valid]=np.minimum(hi[valid],np.maximum(t0,t1))
    return np.flatnonzero(hi>=lo)

def compile_bvh():
    # Retain the C25B validated BVH routines, add per-ray source-face exclusions
    # and closest hits in both directions along the visible portion of each ray.
    orig=read(B/'stageC2-5b/qa/occlusion.cpp')
    src=orig[:orig.index('int main()')]
    src=src.replace('struct Tree{','int skip1=-1,skip2=-1;\nstruct Tree{').replace('int idx=indices[i];','int idx=indices[i];if(idx==skip1 || idx==skip2)continue;')
    src+=r"""
int main(){
    auto h=read<uint32_t>(3);
    auto p=read<P>(h[0]);auto f=read<F>(h[1]);auto probes=read<std::array<double,9>>(h[2]);
    auto v=[&](uint32_t i){auto a=p.at(i);return V{a[0],a[1],a[2]};};
    Tree t;
    t.t.reserve(f.size());
    for(const auto& g:f)t.add(v(g[0]),v(g[1]),v(g[2]));
    p.clear();p.shrink_to_fit();f.clear();f.shrink_to_fit();
    t.init();
    constexpr double eps=1.e-8,near=.001;
    for(const auto& q:probes){
        V x={q[0],q[1],q[2]},d={q[3],q[4],q[5]},y{},neg{};
        skip1=int(q[7]);skip2=int(q[8]);
        for(int k=0;k<3;k++){y[k]=x[k]+(q[6]-near)*d[k];x[k]+=eps*d[k];neg[k]=-d[k];}
        double a=q[6]-near-eps,b=a;
        int i=-1,j=-1;
        t.hit(0,x,d,a,i);t.hit(0,y,neg,b,j);
        double out[4]={double(i),a+eps,double(j),q[6]-near-b};
        assert(fwrite(out,8,4,stdout)==4);
    }
}
"""
    exe=S/'rays'
    subprocess.run(['clang++','-O3','-std=c++20','-x','c++','-','-o',str(exe)],input=src.encode(),
                   env={**os.environ,'TMPDIR':str(S)},check=True)
    return exe

def witness(rec,m,i,t):
    hit=np.array(rec['xyz'])+np.array(rec['toward_camera'])*t
    return dict(object_id=m['id'],name=m['name'],face=int(i),distance_from_sample_BU=float(t),
                distance_from_camera_plane_BU=float(rec['depth_BU']-t),xyz=hit.tolist())

def trace(rows):
    exe=compile_bvh()
    active=[r for r in rows if r['in_frame']]
    origin=np.array([r['xyz'] for r in active])
    dirs=np.array([r['toward_camera'] for r in active])
    depth=np.array([r['depth_BU'] for r in active])
    skip=np.array([r['excluded_host_faces'] for r in active])
    near=[[] for _ in active];front=[[] for _ in active]
    candidates=[]
    for m in spec:
        idx=rays_hit_box(origin,dirs,depth,m)
        candidates.append(len(idx))
        if not len(idx):continue
        obj=load(m)
        assert digest(obj.p)==m['world_sha256'] and digest(obj.f)==m['faces_sha256']
        # Compress the host by retaining a face map if removing zero area faces.
        zero=get(D/'host.json')['zero_area'][str(m['id'])]
        if zero:
            mask=np.ones(len(obj.f),bool);mask[zero]=False;ids=np.flatnonzero(mask)
            q=obj.f[mask]
            omit=np.searchsorted(ids,skip[idx])
            assert np.array_equal(ids[omit],skip[idx])
        else:
            q=obj.f;ids=None
            omit=np.full((len(idx),2),-1)
        assert m['id']!=0 or ids is not None
        # Crop by exact ray bundle coordinate bounds, with a conservative margin.
        # This avoids allocating a whole production-model BVH for a tiny target.
        ends=origin[idx]+dirs[idx]*depth[idx,None]
        nearp=np.minimum(origin[idx],ends).min(0)-1.e-9
        farp=np.maximum(origin[idx],ends).max(0)+1.e-9
        keep=np.ones(len(q),bool)
        u,v,w=q.T
        for k in range(3):
            a=obj.p[:,k].astype(float)
            low=a<nearp[k];high=a>farp[k]
            keep&=~((low[u]&low[v]&low[w])|(high[u]&high[v]&high[w]))
        if not keep.any():continue
        indices=np.flatnonzero(keep)
        if ids is not None:
            ids=ids[indices]
            omit=np.searchsorted(ids,skip[idx])
            assert np.array_equal(ids[omit],skip[idx])
        else:ids=indices
        f=q[keep]
        probes=np.ascontiguousarray(np.column_stack((origin[idx],dirs[idx],depth[idx],omit)),dtype='<f8')
        with subprocess.Popen([str(exe)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,cwd=S) as child:
            child.stdin.write(struct.pack('<III',len(obj.p),len(f),len(idx)))
            for data in [obj.p,f,probes]:child.stdin.write(memoryview(data).cast('B'))
            child.stdin.close();buf=child.stdout.read();assert child.wait()==0
        result=np.frombuffer(buf,dtype='<f8').reshape(len(idx),4)
        for row,(face,t,other,last) in zip(idx,result):
            assert (face<0)==(other<0)
            if face<0:continue
            assert EPS<t<=last+1e-10 and last<=active[row]['depth_BU']-NEAR
            near[row].append(witness(active[row],m,ids[int(face)],t))
            front[row].append(witness(active[row],m,ids[int(other)],last))
        print(m['id'],'rays',len(idx),'hits',int((result[:,0]>=0).sum()),flush=True)
    for i,r in enumerate(active):
        r['visible']=not near[i]
        if not near[i]:continue
        r['first_from_sample']=min(near[i],key=lambda k:k['distance_from_sample_BU'])
        r['first_from_camera']=min(front[i],key=lambda k:k['distance_from_camera_plane_BU'])
        r['occluding_object_ids']=[q['object_id']for q in near[i]]
    return candidates

def report(rows,candidates):
    camera_order=list(dict.fromkeys(r['camera'] for r in rows));summary=[]
    for key in camera_order:
        samples=[r for r in rows if r['camera']==key]
        assert len(samples)==12
        uses=[r for r in samples if r['in_frame']]
        hidden=[r for r in uses if not r['visible']]
        min_t=min((r['first_from_sample']['distance_from_sample_BU'] for r in hidden),default=None)
        front_min=min((r['first_from_camera']['distance_from_sample_BU'] for r in hidden),default=None)
        max_t=max((r['first_from_camera']['distance_from_sample_BU'] for r in hidden),default=None)
        summary.append(dict(frame=samples[0]['frame'],key=key,label=samples[0]['label'],in_frame=len(uses),
                      blocked=len(hidden),visible=len(uses)-len(hidden),nearest_blocker_BU=min_t,camera_hit_min_to_sample_BU=front_min,camera_hit_max_to_sample_BU=max_t))
    counts=dict(total_samples=len(rows),in_frame=sum(a['in_frame'] for a in summary),visible=sum(a['visible'] for a in summary),
                frames_with_samples=sum(a['in_frame']>0 for a in summary),frames_with_visible=sum(a['visible']>0 for a in summary))
    save(D/'visibility.json',dict(sha256=meta['sha256'],cameras_sha256=sha(CAM),source_epsilon_BU=EPS,
       clip_BU=[NEAR,FAR],object_candidate_rays=candidates,counts=counts,cameras=summary,samples=rows))
    with (D/'visibility.csv').open('w',encoding='utf-8-sig',newline='') as stream:
        w=csv.writer(stream)
        w.writerow(['机位序号','机位','名称','入画点数','被遮挡','可见数','从样本出发的最近遮挡距离 BU','从相机首击面到样本的最小距离 BU','从相机首击面到样本的最大距离 BU'])
        for q in summary:w.writerow(list(q.values()))
    print(counts)
    for q in summary:
        if q['in_frame']:print(q['key'],q['visible'],q['nearest_blocker_BU'],q['camera_hit_max_to_sample_BU'])
if __name__=='__main__':
    rows=camera_rows()
    report(rows,trace(rows))

