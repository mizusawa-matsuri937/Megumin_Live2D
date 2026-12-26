"""Use the read-only C2-1 SAT routines with wider, checked, per-pair dyadic scaling."""
from pathlib import Path
import hashlib,struct,tempfile,subprocess,os
import numpy as np
D=Path(__file__).resolve().parent
source=D.parents[2]/'stageC2/geometry/triangle_audit.cpp'

def compile_test(folder):
    src=source.read_text()
    assert hashlib.sha256(src.encode()).hexdigest()=='c57e0683f6454fc86454f787913bdb4fde078944d8c439a66e5f9509f10df570'
    # No remeshing or coordinate rounding. Global coordinates need >32 bits near a zero crossing.
    for old,new in [
        ('using Pt=array<int32_t,3>;', 'using Pt=array<int64_t,3>;'),
        ('using V=array<i64,3>;', 'using V=array<i128,3>;'),
        ('i64 l=cross', 'i128 l=cross'),
        ('v>=-(1<<29) && v<(1<<29)','v>=-(1ll<<60) && v<(1ll<<60)'),
        ('    Verdict result=classify(f,g,shared,pivot);',r'''
    // Each coordinate is an exact signed integer. Translate by the first point
    // and divide out common powers of 2 per axis. All coordinates stay exact.
    // An orientation determinant is a sum of six products. At most one
    // difference per axis occurs in each product. Bound total magnitude first.
    int bits=0;
    for(int k=0;k<3;k++) {
        const int64_t origin=f[0][k];
        int64_t lo=0,hi=0;
        uint64_t mask=0;
        for(Shape* tri:{&f,&g})for(auto& q:*tri) {
            int64_t v=(q[k]-=origin);
            lo=std::min(lo,v);hi=std::max(hi,v);
            mask|=uint64_t(v);
        }
        int shift=mask?__builtin_ctzll(mask):0;
        if(shift)for(Shape* tri:{&f,&g})for(auto& q:*tri)q[k]>>=shift;
        if (shared) pivot[k]=(pivot[k]-origin)>>shift;
        if(mask)bits+=64-__builtin_clzll(uint64_t(hi-lo)>>shift);
    }
    assert(bits<=123);
    Verdict result=classify(f,g,shared,pivot);''')]:
        assert src.count(old)==1
        src=src.replace(old,new)
    binary=str(Path(folder)/'verify')
    subprocess.run(['clang++','-std=c++20','-O3','-x','c++','-','-o',binary],input=src.encode(),env={**os.environ,'TMPDIR':folder},check=True)
    return binary

def exact_coordinates(p):
    u=np.empty(p.shape,dtype='<i8')
    scales=[]
    for k in range(3):
        x=p[:,k]
        nonzero=x[x!=0]
        power=24-int(np.frexp(nonzero)[1].min()) if nonzero.size else 0
        # float32 mantissas have at most 24 significant bits.
        scaled=np.ldexp(x.astype(np.float64),power)
        if np.abs(scaled).max()>=2**60:
            while np.abs(scaled).max()>=2**60 and np.array_equal(scaled/2,np.rint(scaled/2)):
                power-=1
                scaled/=2
        assert np.abs(scaled).max()<2**60,(k,power)
        u[:,k]=scaled
        assert np.array_equal(np.ldexp(u[:,k].astype(float),-power),x)
        scales.append(power)
    return u,scales

def sat(points,triangles,translation,face_ids=None):
    u,scales=exact_coordinates(points)
    with tempfile.TemporaryDirectory(dir=D) as folder:
        exe=compile_test(folder)
        with subprocess.Popen([exe],stdin=subprocess.PIPE,stdout=subprocess.PIPE,cwd=folder) as child:
            child.stdin.write(struct.pack('<II',len(u),len(triangles)))
            for data in [u,np.ascontiguousarray(triangles,dtype='<u4')]:
                child.stdin.write(memoryview(data).cast('B'))
            child.stdin.close()
            res=child.stdout.read()
            assert child.wait()==0
    matrix=np.frombuffer(res,dtype='<u8',count=15).reshape(5,3)
    names=['disjoint','ordinary_adjacency','extra_touch','coplanar_overlap','strict_crossing']
    degree=np.bincount(triangles.ravel())
    assert int(matrix[:,1].sum()+2*matrix[:,2].sum())==int(np.dot(degree,degree-1)//2)
    out={'exact_axis_powers_2':scales,'triangles_tested':len(triangles),'bbox_pairs':int(matrix.sum()),
         'counts_by_number_of_shared_xyz_0_1_2':{n:v.tolist() for n,v in zip(names,matrix)},
         'abnormal_pairs':int(matrix[2:].sum()),'examples':{}}
    start=120
    for k in range(2,5):
        n=struct.unpack_from('<I',res,start)[0];start+=4
        events=np.frombuffer(res,dtype='<u4',count=3*n,offset=start).reshape(-1,3)
        start+=12*n
        if not n:continue
        a=points[triangles[events[:,0]]];b=points[triangles[events[:,1]]]
        lo=np.maximum(a.min(1),b.min(1)).astype(float)
        hi=np.minimum(a.max(1),b.max(1)).astype(float)
        diag=np.linalg.norm(hi-lo,axis=1)
        pairs=events[:,:2] if face_ids is None else face_ids[events[:,:2]]
        examples=[dict(face_ids=pairs[i].tolist(),blender_overlap_box_center=(((lo[i]+hi[i])*.5+translation)[[0,2,1]]*[1,-1,1]).tolist(),
                       overlap_box_diagonal=float(diag[i])) for i in np.argsort(-diag)[:30]]
        out['examples'][names[k]]=dict(witnesses=n,unique_faces=len(np.unique(pairs)),largest_bbox_pairs=examples)
    assert start==len(res)
    return out

