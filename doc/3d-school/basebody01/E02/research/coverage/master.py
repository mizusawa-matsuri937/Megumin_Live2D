"""Confirm that E02 merged panels share the same per-face policy as the source triangles."""
from pathlib import Path
import json,hashlib,runpy
import numpy as np
here=Path(__file__).resolve().parent
E=here.parents[1]
api=runpy.run_path(str(E/'src/coverage.py'))
BITS=api['BITS']
def sha(a):return hashlib.sha256(np.ascontiguousarray(a).view(np.uint8)).hexdigest()
def summary(v,f,region,parent,mask,guard):
    n=190976
    assert np.array_equal(mask[:n:2],mask[1:n:2]) and np.array_equal(guard[:n:2],guard[1:n:2])
    assert np.array_equal(region[:n:2],region[1:n:2]) and np.array_equal(parent[:n:2],parent[1:n:2])
    assert not np.any(mask&guard)
    a=np.r_[mask[:n:2],mask[n:]];b=np.r_[guard[:n:2],guard[n:]]
    report=dict(triangles=len(mask),pairs=n//2,display_polygons=len(a),pair_conflicts=0,
        v_fingerprint=sha(v),f_fingerprint=sha(f),region_fingerprint=sha(region),parent_fingerprint=sha(parent),
        mask_sha256=sha(mask),guard_sha256=sha(guard),polygon_mask_sha256=sha(a),polygon_guard_sha256=sha(b),
        per_item={},combinations={})
    for k,p in BITS.items():
        report['per_item'][k]=dict(bit=p,candidates_triangles=int(np.count_nonzero(mask&p)),guards_triangles=int(np.count_nonzero(guard&p)),
            candidates_polygons=int(np.count_nonzero(a&p)),guards_polygons=int(np.count_nonzero(b&p)))
    counts=np.bincount(a,minlength=256)
    values=np.arange(256)
    for i in range(256):report['combinations'][str(i)]=int(counts[(values&i)>0].sum())
    tests=[]
    for i in [0,1,3,63,127,255,191,63,3,0,255,0]:
        vis=api['hide'](a,i)
        assert vis.sum()==report['combinations'][str(i)]
        tests.append(dict(bits=i,suppressed=int(vis.sum()),sha256=sha(vis)))
    assert tests[0]==tests[-1] and tests[5]==tests[-2] and tests[3]==tests[7]
    assert sha(mask)==report['mask_sha256'] and sha(guard)==report['guard_sha256']
    report['roundtrip']=tests
    return report
if __name__=='__main__':
    d=np.load(E/'work/master.npz')
    v,f,r,p=(d[k] for k in ('V','F','region','parent'))
    mask,guard=api['from_arrays'](v,f,r,p,True)
    report=summary(v,f,r,p,mask,guard)
    (here/'master.json').write_text(json.dumps(report,indent=2)+'\n')
    print('pairs',report['pairs'],'conflicts',report['pair_conflicts'])
    print('bits',[(x['bits'],x['suppressed']) for x in report['roundtrip']])
    print('items',report['per_item'])
