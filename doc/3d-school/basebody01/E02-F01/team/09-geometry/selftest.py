"""Independent integer segment/triangle oracle for the additional shared-pair check."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import random
import tempfile

import numpy as np
import inspect_mesh as qa


def cross(a,b):
    return tuple(a[(i+1)%3]*b[(i+2)%3]-a[(i+2)%3]*b[(i+1)%3] for i in range(3))


def dot(a,b):
    return sum(x*y for x,y in zip(a,b))


def minus(a,b):
    return tuple(x-y for x,y in zip(a,b))


def segment_hits(a,b,c,d):
    """Closed segment a..b against triangle O,c,d with integer coordinates."""
    zero = (0,0,0)
    n = cross(c,d)
    p,q = dot(a,n),dot(b,n)
    if p*q>0:
        return False

    def inside(x,scale=1):
        # Half-space tests using homogeneous x/scale in the target plane.
        return all(dot(n,cross(minus(v,u),minus(x,tuple(scale*z for z in u))))>=0
                   for u,v in [(zero,c),(c,d),(d,zero)])

    if p!=q:
        x = tuple((u*q-v*p)*(1 if q>p else -1) for u,v in zip(a,b))
        return inside(x,abs(q-p))
    if inside(a) or inside(b):
        return True

    def intersects(u,v):
        def side(x,y,z):
            return dot(n,cross(minus(y,x),minus(z,x)))
        if any(max(a[k],b[k])<min(u[k],v[k]) or max(u[k],v[k])<min(a[k],b[k])
               for k in range(3)):
            return False
        return (side(u,v,a)*side(u,v,b)<=0 and side(a,b,u)*side(a,b,v)<=0)

    return any(intersects(u,v) for u,v in [(zero,c),(c,d),(d,zero)])


def trial(lib):
    rng = random.Random(735)
    counts = {}
    for shared in [1,2]:
        for flat in [False,True]:
            tested = hits = 0
            while tested<2000:
                def vector():
                    return tuple(rng.randrange(-7,8) for _ in range(2))+(0 if flat else rng.randrange(-7,8),)
                a,b,c,d = [vector() for _ in range(4)]
                if shared==2:
                    c=a
                if not any(cross(a,b)) or not any(cross(c,d)):
                    continue
                if shared==1:
                    expected = segment_hits(a,b,c,d) or segment_hits(c,d,a,b)
                    v = np.array([(0,0,0),a,b,c,d],'f')
                    f = np.array([[0,1,2],[0,3,4]],'i')
                else:
                    # Two non-degenerate triangles of common base O..a.
                    # Their open interiors intersect iff the heights onto
                    # the base are collinear and point the same way.
                    lhs,rhs = cross(a,b),cross(a,d)
                    expected = not any(cross(lhs,rhs)) and dot(lhs,rhs)>0
                    v = np.array([(0,0,0),a,b,d],'f')
                    f = np.array([[0,1,2],[1,0,3]],'i')
                order = np.array(rng.sample(range(len(v)),len(v)),dtype='i')
                v2=np.empty_like(v)
                v2[order]=v
                f=order[f]
                rng.shuffle(f[0])
                rng.shuffle(f[1])
                q = qa.adjacent(lib,v2,f)
                actual = q['extra_vertex_contacts']+q['extra_edge_overlaps']
                assert q['vertex_only_pairs']==(shared==1) and q['edge_pairs']==(shared==2), q
                assert actual==expected, (v2,f,expected,q)
                tested+=1
                hits+=actual
            counts['shared_%d_%s'%(shared,'flat' if flat else '3d')] = dict(tested=tested,defects=hits)
    return counts


def regression(lib):
    v = np.array([[0,0,0],[1,0,0],[0,1,0],[0,0,1]],'f')
    f = np.array([[0,2,1],[0,1,3],[0,3,2],[1,2,3]],'i')
    r = qa.scan(lib,v,f,False)
    assert r['ok'] and r['all_intersections']==0 and r['orientation']=='outward',r
    assert 'nonpositive_volume' in qa.scan(lib,v,f[:,::-1].copy(),False)['issues']
    assert 'boundary_edges' in qa.scan(lib,v,f[:-1],False)['issues']
    g=f.copy()
    g[0]=g[0,::-1]
    assert 'inconsistent_winding_edges' in qa.scan(lib,v,g,False)['issues']
    g=f.copy()
    g[0]=[0,1,1]
    assert 'zero_area_faces' in qa.scan(lib,v,g,False)['issues']
    assert 'duplicate_faces' in qa.scan(lib,v,np.vstack([f,f[:1]]),False)['issues']
    # Disjoint indices can still cross, independently of the added adjacency path.
    v2=np.array([[0,0,0],[1,0,0],[0,1,0],[.25,.25,-1],[.25,.25,1],[.2,.8,1]],'f')
    crossing=qa.scan(lib,v2,np.array([[0,1,2],[3,4,5]],'i'),False)
    assert crossing['self_intersections']==crossing['all_intersections']==1
    q=np.array([[0,1,2,3]],'i')
    assert qa.quad_pair_test(q,np.array([[0,1,2],[2,3,0]],'i'))==0
    assert qa.quad_pair_test(q,np.array([[1,2,3],[1,3,0]],'i'))==0
    assert qa.quad_pair_test(q,np.array([[0,1,2],[2,0,3]],'i'))==1
    table = np.arange(300000*3,dtype=np.int32).reshape(-1,3)
    rows = [np.array([4,131071,200000]),np.array([0,131072,299999])]
    new = table.copy()
    new[np.concatenate(rows)] *= -1
    assert qa.restored_digest(new,rows,[table[k] for k in rows])==qa.digest(table)
    with tempfile.TemporaryDirectory(dir=qa.OUT) as tmp:
        # Synthetic test embeds only the two approved local patches in
        # zero-filled tables. No full body is opened by this process.
        files = [np.load(qa.ROOT/'work'/(s+'.npz')) for s in 'LR']
        points = np.zeros((max(d['ids'].max() for d in files)+2,3),'f')
        tris = np.zeros((max(d['faces'].max() for d in files)+2,3),'i')
        for d in files:
            points[d['ids']] = d['v']
            tris[d['faces']] = d['ids'][d['f']]
        ref = dict(vertex_sha256=qa.digest(points),face_sha256=qa.digest(tris))
        for d,s in zip(files,'LR'):
            match = np.load(qa.ROOT/'work'/f'fit{s}.npz')['v']
            points[d['ids']] = match
            np.savez(Path(tmp)/f'reopen{s}.npz', v=match,ids=d['ids'],f=d['f'],q=d['q'])
            d.close()
        src = Path(tmp)/'reopen.npz'
        assert qa.patch_embedding(src,points,tris,ref)['ok']
        points[-1]=1
        assert not qa.patch_embedding(src,points,tris,ref)['ok']
    return ['closed_tetrahedron','inward_tetrahedron','hole','inconsistent_winding',
            'zero_face','duplicate_face','disjoint_index_crossing','diagonal_02','diagonal_13','wrong_quad',
            'streaming_restoration','local_embedding','outside_patch_change']


if __name__=='__main__':
    with qa.audit.kernel() as kernel:
        report = dict(shared=trial(kernel), cases=regression(kernel),
                      source_sha256={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in
                        (Path(__file__),qa.OUT/'inspect_mesh.py',qa.OUT/'shared.cpp')})
    report['ok']=True
    (qa.OUT/'selftest.json').write_text(json.dumps(report,indent=2)+'\n')
    print(report)
