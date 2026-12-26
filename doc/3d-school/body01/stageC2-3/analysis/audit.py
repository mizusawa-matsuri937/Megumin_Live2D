"""Persistence of distal surface branches and exact self-intersection checks, static GLB only."""
from check import read,np,A,D,sys,struct,json
import subprocess,tempfile

def run_cpp(source,bufs):
    with tempfile.TemporaryDirectory(dir=D) as tmp:
        binary=tmp+'/audit'
        subprocess.run(['clang++','-std=c++17','-O3',str(source),'-o',binary],check=True)
        with subprocess.Popen([binary],stdin=subprocess.PIPE,stdout=subprocess.PIPE) as child:
            for b in bufs:child.stdin.write(memoryview(b).cast('B'))
            child.stdin.close()
            raw=child.stdout.read()
            assert child.wait()==0
        return raw

def branches(t,p,translation):
    n=len(p);order=np.argsort(p[:,2],kind='stable')
    rank=np.empty(n,np.uint32);rank[order]=np.arange(n,dtype=np.uint32)
    buf=run_cpp(D/'tips.cpp',[struct.pack('<II',n,len(t)),np.ascontiguousarray(rank[t],dtype='<u4')])
    triples=order[np.frombuffer(buf,dtype='<u4').reshape(-1,3)]
    start,mate,end=triples.T
    h=float(np.ptp(p[:,2]));z0=float(p[:,2].min())
    span=p[end,2]-p[start,2]
    out=[]
    for i in np.argsort(-span):
        s,m,e=triples[i]
        if span[i]<.012*h and s!=e:continue
        row=dict(tip_xyz=(p[s]+translation).round(9).tolist(),
                 tip_z_fraction=float((p[s,2]-z0)/h))
        if s==e:
            row.update(survives=True)
        else:
            row.update(join_xyz=(p[e]+translation).round(9).tolist(),
                       joins_branch_born_at_xyz=(p[m]+translation).round(9).tolist(),
                       join_z_fraction=float((p[e,2]-z0)/h),length_z_over_total=float(span[i]/h))
        out.append(row)
    return dict(method='Connected sublevels of the triangular mesh from distal minimum Z upward. At a merge, the lower minimum survives. Reported lengths are Z projections.',
                height_BU=h,detected_minima_over_0_012=int((span>=.012*h).sum()),surviving_components=int((start==end).sum()),branches=out)

def fixed_coordinates(p):
    # Independent positive rescaling for each axis preserves intersections and contacts.
    out=np.empty(p.shape,dtype='<i4');scales=[]
    for k in range(3):
        x=p[:,k]
        for i in (16,20,24,26,27,28,29,30,31,32,33,34,35,36,37,38,39,40):
            v=np.ldexp(x,i)
            if np.array_equal(v,np.rint(v)):break
        else:raise ValueError('Exact integer scale unavailable')
        while np.count_nonzero(v%2)==0 and i>0:
            v/=2;i-=1
        offset=int(round((v.max()+v.min())*.5))
        v-=offset
        assert v.min()>=-(1<<29) and v.max()<(1<<29),(k,i,v.min(),v.max())
        out[:,k]=v
        assert np.array_equal(x,np.ldexp(out[:,k].astype(float)+offset,-i))
        scales.append(dict(power2=i,offset=offset))
    return out,scales

def sat(t,orig,p,translation):
    ints,scale=fixed_coordinates(p)
    m=np.sort(t,axis=1)
    order=np.lexsort((m[:,2],m[:,1],m[:,0]))
    repeated=order[1:][(m[order[1:]]==m[order[:-1]]).all(1)]
    del m,order
    duplicate_examples=orig[repeated[:10]].tolist()
    if len(repeated):
        keep=np.ones(len(t),bool);keep[repeated]=False
        t=t[keep];orig=orig[keep]
    buf=run_cpp(A/'triangle_audit.cpp',[struct.pack('<II',len(p),len(t)),ints,np.ascontiguousarray(t,dtype='<u4')])
    vals=np.frombuffer(buf,dtype='<u8',count=15).reshape(5,3)
    names=['separate','simplex_only','extra_contact','coplanar_overlap','strict_crossing']
    degree=np.bincount(t.ravel());edges=int(np.dot(degree,degree-1)//2)
    assert int(vals[:,1].sum()+2*vals[:,2].sum())==edges
    out={'exact_scales':scale,'duplicate_triangles_skipped':len(repeated),'duplicate_examples':duplicate_examples,
         'faces_tested':len(t),'bbox_candidates':int(vals.sum()),
         'counts_by_shared_positions_0_1_2':{name:item.tolist() for name,item in zip(names,vals)},
         'vertex_coverage_verified':True,'examples':{}}
    offset=120
    for kind in range(2,5):
        n=struct.unpack_from('<I',buf,offset)[0];offset+=4
        samples=np.frombuffer(buf,dtype='<u4',count=n*3,offset=offset).reshape(-1,3)
        offset+=n*12
        if not n:continue
        rows=[]
        a,b=t[samples[:,0]],t[samples[:,1]]
        lo=np.maximum(p[a].min(1),p[b].min(1))+translation
        hi=np.minimum(p[a].max(1),p[b].max(1))+translation
        diagonal=np.linalg.norm(hi-lo,axis=1)
        for j in np.argsort(-diagonal)[:24]:
            rows.append(dict(face_ids=orig[samples[j,:2]].tolist(),shared=int(samples[j,2]),
                             approx_xyz=(.5*(lo[j]+hi[j])).round(9).tolist(),overlap_box_diagonal=float(diagonal[j])))
        out['examples'][names[kind]]=dict(reported=n,distinct_faces=len(np.unique(samples[:,:2])),largest_overlapping_bounds=rows)
    assert offset==len(buf)
    return out

if __name__=='__main__':
    f,t,orig,local,tr,metadata=read()
    del f
    regression='--check-c01' in sys.argv
    if not regression:
        b=branches(t,local,tr)
        print('Branch count',b['detected_minima_over_0_012'],b['surviving_components'],flush=True)
        (D/'branches.json').write_text(json.dumps(b,indent=2)+'\n')
    tests=sat(t,orig,local,tr)
    print(tests['counts_by_shared_positions_0_1_2'])
    if regression:
        assert tests['counts_by_shared_positions_0_1_2']['strict_crossing']==[3,6,0]
    else:
        (D/'intersections.json').write_text(json.dumps(tests,indent=2)+'\n')

