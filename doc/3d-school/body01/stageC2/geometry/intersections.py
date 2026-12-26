"""Run exact intersection tests in a temporary local process. Store compact statistics only."""
from connectivity import D,data,np,json,mapped_arrays
import subprocess, tempfile,struct,resource

def main():
    with tempfile.TemporaryDirectory(dir=D) as temp:
        binary=temp+'/triangle_audit'
        subprocess.run(['clang++','-std=c++17','-O3',str(D/'triangle_audit.cpp'),'-o',binary],check=True)
        f,g,good,p,sha=data(local=True)
        del f
        q=np.ascontiguousarray(p*(2**29),dtype='<i4')
        assert np.array_equal(p,np.ldexp(q.astype(float),-29))
        t=g[good];del g
        with subprocess.Popen([binary],stdin=subprocess.PIPE,stdout=subprocess.PIPE) as child:
            child.stdin.write(struct.pack('<II',len(q),len(t)))
            child.stdin.write(memoryview(q).cast('B'))
            child.stdin.write(memoryview(t).cast('B'))
            child.stdin.close()
            raw=child.stdout.read()
            assert child.wait()==0
    p+=mapped_arrays()[2][[0,2,1]]*[1,-1,1]
    vals=np.frombuffer(raw,dtype='<u8',count=15).reshape(5,3)
    names=['disjoint','shared_simplex_only','extra_boundary_contact','coplanar_area_overlap','noncoplanar_interior_crossing']
    print(vals)
    out={'sha256':sha,'valid_faces':len(t),'skipped_zero_area':int((~good).sum()),
         'tested_inclusive_bbox_pairs':int(vals.sum()),'counts_by_shared_positions_0_1_2':{n:v.tolist() for n,v in zip(names,vals)},
         'integer_scale':2**29,'method':'AABB tree, exact closed SAT, geometric shared edges/vertices excluded only when they are the full intersection.',
         'cases':{}}
    offset=15*8
    original=np.flatnonzero(good)
    for k in range(2,5):
        size=struct.unpack_from('<I',raw,offset)[0];offset+=4
        rows=np.frombuffer(raw,dtype='<u4',count=size*3,offset=offset).reshape(-1,3)
        offset+=size*12
        if not size:continue
        assert size==int(vals[k].sum()),'Too many examples'
        a,b=t[rows[:,0]],t[rows[:,1]]
        pts=p[np.column_stack([a,b])]
        span=np.ptp(pts,axis=1)
        lo=np.maximum(p[a].min(1),p[b].min(1));hi=np.minimum(p[a].max(1),p[b].max(1))
        centers=(lo+hi)/2
        hist,bins=np.histogram(centers[:,2],bins=np.linspace(0,1,11))
        ids=np.argsort(np.linalg.norm(hi-lo,axis=1))[::-1]
        examples=[dict(face_ids=original[rows[i,:2]].tolist(),shared_positions=int(rows[i,2]),
                       overlap_box_min=lo[i].round(9).tolist(),overlap_box_max=hi[i].round(9).tolist())
                  for i in ids[:10]]
        out['cases'][names[k]]=dict(num_pairs=size,distinct_faces=len(np.unique(rows[:,:2])),
                                    z_histogram_0_to_1_step_01=hist.tolist(),
                                    max_pair_bbox_span=span.max(0).round(9).tolist(),
                                    max_overlapping_bbox_diagonal=float(np.linalg.norm(hi-lo,axis=1).max()),
                                    examples_by_box_diagonal=examples)
        print(names[k],hist,examples[:1])
    assert offset==len(raw)
    degrees=np.bincount(t.ravel())
    total_shared_pairs=int(np.dot(degrees,degrees-1)//2)
    assert int(vals[:,2].sum())==7476111
    assert int(vals[:,1].sum()+2*vals[:,2].sum())==total_shared_pairs
    out['vertex_pair_combinatorics_check_passed']=True
    print('Python peak RSS',resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    (D/'intersections.json').write_text(json.dumps(out,indent=2,ensure_ascii=False)+'\n')
if __name__=='__main__':main()

