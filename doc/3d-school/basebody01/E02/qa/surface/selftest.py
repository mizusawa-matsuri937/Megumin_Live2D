"""Synthetic audit regressions only. Does not open any project geometry."""
import json
import sys
import time
from itertools import combinations
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]/'src'))
import audit


def sub(a,b):
    return tuple(x-y for x,y in zip(a,b))


def dot(a,b):
    return sum(x*y for x,y in zip(a,b))


def cross(a,b):
    return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])


def integers(a):
    return [tuple(int(float(x)*2**149) for x in row) for row in a]


def sat(a,b):
    # Independent exact integer separating axes. All inputs are nondegenerate.
    ea=[sub(a[(k+1)%3],a[k]) for k in range(3)]
    eb=[sub(b[(k+1)%3],b[k]) for k in range(3)]
    na,nb=cross(ea[0],ea[1]),cross(eb[0],eb[1])
    assert any(na) and any(nb)
    for axis in [na,nb]+[cross(x,y)for x in ea for y in eb]+[cross(na,x)for x in ea]+[cross(nb,x)for x in eb]:
        x=[dot(axis,p) for p in a];y=[dot(axis,p)for p in b]
        if min(x)>max(y) or min(y)>max(x):
            return False
    return True


def predicate_test(lib, seed, count=6000):
    tested=0
    for i in range(count):
        if i%3==0:
            raw = seed.integers(0,2**32,(4,3),dtype=np.uint32)
            raw[(raw&0x7f800000)==0x7f800000] &= 0xff7fffff
            v = raw.view(np.float32)
        elif i%3==1:
            v=seed.integers(-10000,10000,(4,3)).astype(np.float32)
            v[3]=v[0]+v[1]-v[2]
            if i%2:v[2]=v[0]+2*(v[1]-v[0])
        else:
            v=seed.uniform(-1,1,(4,3)).astype(np.float32)
        a,b,c,d=integers(v)
        u,w,t=sub(b,a),sub(c,a),sub(d,a)
        exact2=cross(u,w)[2]
        exact3=dot(cross(u,w),t)
        for fn,exact in [(lib.probe_orient2,exact2),(lib.probe_orient3,exact3)]:
            value=fn(v.ctypes.data)
            assert (value>0)-(value<0)==(exact>0)-(exact<0), (v, value, exact)
            tested+=1
    return tested


def sphere(n=360,m=720):
    theta=np.arange(m)[None,:]*2*np.pi/m
    phi=np.arange(1,n)[:,None]*np.pi/n
    x=np.cos(theta)*np.sin(phi)
    y=np.sin(theta)*np.sin(phi)
    z=np.broadcast_to(np.cos(phi),x.shape)
    vertices=np.vstack(([0,0,1],np.stack((x,y,z),2).reshape(-1,3),[0,0,-1]))
    vertices=vertices*[.13,.18,.47]+[.03,0,.52]
    rows=1+np.arange((n-1)*m,dtype=np.int32).reshape(n-1,m)
    a=rows[:-1].ravel(); b=np.roll(rows[:-1],-1,axis=1).ravel()
    top=np.stack((np.zeros(m,np.int32),rows[0],np.roll(rows[0],-1)),1)
    bottom=np.stack((np.full(m,len(vertices)-1,np.int32),np.roll(rows[-1],-1),rows[-1]),1)
    faces=np.vstack((top,np.stack((a,a+m,b),1),np.stack((b,a+m,b+m),1),bottom))
    return vertices.astype(np.float32),faces.astype(np.int32)


def test():
    tests=[]
    seed=np.random.default_rng(20261221)
    with audit.kernel() as lib:
        count=predicate_test(lib,seed)
        tests.append(dict(case='arbitrary_integer_orientation',tested=count))
        print('Predicates',count,flush=True)
        base=[[0,0,0],[1,0,0],[0,1,0]]
        small=float(np.nextafter(np.float32(0),np.float32(1)))
        for name,other,expected in [
            ('cross',[[.25,.25,1],[.25,.25,-1],[.75,.25,-1]],1),
            ('edge_point',[[.5,.5,1],[.5,.5,-1],[1.5,.5,0]],2),
            ('tangent_vertex',[[.25,.25,0],[.25,.25,1],[.75,.25,1]],2),
            ('tangent_edge',[[-.5,.5,0],[1.5,.5,0],[.5,.5,1]],2),
            ('coplanar_overlap',[[.125,.125,0],[.5,.125,0],[.125,.5,0]],3),
            ('coplanar_segment',[[.25,.75,0],[.75,.25,0],[1,1,0]],4),
            ('coplanar_vertex',[[1,0,0],[1,1,0],[2,0,0]],4),
            ('coplanar_disjoint',[[.75,.75,0],[1,.75,0],[.75,1,0]],0),
            ('one_subnormal_gap',[[.125,.125,small],[1,0,small],[0,1,small]],0),
        ]:
            for flip in (False,True):
                a=base[::-1] if flip else base
                v=np.array(a+other,dtype=np.float32)
                actual=lib.probe_pair(v.ctypes.data)
                assert actual==expected,(name,actual)
                assert bool(actual)==sat(integers(v[:3]),integers(v[3:]))
            tests.append(dict(case=name,kind=expected))
        for flat in (False,True):
            v=seed.uniform(-1,1,(303,3)).astype(np.float32)
            if flat:v[:,2]=.25
            f=np.arange(len(v),dtype=np.int32).reshape(-1,3)
            r=audit.scan(v,f,lib)
            integer=[integers(v[face]) for face in f]
            ref=sum(sat(a,b)for a,b in combinations(integer,2))
            assert ref==r['self_intersections'],(ref,r['self_intersections'])
            tests.append(dict(case='triangle_pairs',flat=flat,pairs=5050,contacts=ref))
            print('Exhaustive SAT',flat,ref,flush=True)

        def check(name, vertices, faces, **expected):
            r=audit.scan(np.asarray(vertices,np.float32),np.asarray(faces,np.int32),lib)
            for k,value in expected.items():
                assert r[k]==value,(name,k,r[k],value)
            tests.append(dict(case=name,expected=expected,issues=r['issues']))
            return r

        tetra=[[0,0,0],[1,0,0],[0,1,0],[0,0,1]]
        shell=[[0,2,1],[0,1,3],[1,2,3],[2,0,3]]
        normative = check('closed',tetra,shell,ok=True,face_components=1,vertex_components=1,
                          self_intersections=0,euler=2,orientation='outward',signed_volume_BU3=1/6)
        assert np.allclose(normative['uniform_volume_center_BU'],[.25,.25,.25])
        check('whole_reversed',tetra,[x[::-1]for x in shell],ok=False,orientation='inward')
        check('local_flip',tetra,[shell[0][::-1]]+shell[1:],ok=False,inconsistent_winding_edges=3,
              faces_inconsistent_on_all_edges=1,orientation='undetermined')
        check('boundary',tetra,shell[1:],ok=False,boundary_edges=3)
        check('same_face_permuted',tetra,shell+[[1,2,0]],ok=False,duplicate_faces=1,more_than_two_faces=3)
        check('loose_vertex',tetra+[[.5,.5,.5]],shell,ok=False,loose_vertices=1)
        check('duplicate_vertex',tetra+[tetra[1]],shell,ok=False,duplicate_vertices=1)
        check('zero_length',tetra+[[0,0,0]],[[0,1,4]],ok=False,zero_length_edges=1,zero_area_faces=1)
        check('collinear',tetra+[[0,0,.5]],[[0,3,4]],ok=False,zero_area_faces=1)
        check('repeated_vertex_id',tetra,shell+[[0,1,0]],ok=False,repeated_index_faces=1)
        check('invalid_index',tetra,[[0,1,-1]],ok=False,invalid_faces=1)
        check('nonfinite',tetra+[[np.nan,0,0]],shell,ok=False,invalid_vertices=1)
        opposite=(-np.array(tetra[1:])).tolist()
        suffix=[[i+3 if i else i for i in x[::-1]]for x in shell]
        check('pinched',tetra+opposite,shell+suffix,ok=False,face_components=2,vertex_components=1,
              vertices_multiple_fans=1,nonmanifold_edges=0,self_intersections=0)
        check('disjoint',tetra+(np.array(tetra)+2).tolist(),shell+(np.array(shell)+4).tolist(),
              ok=False,face_components=2,vertex_components=2,self_intersections=0)
        check('same_points_distinct_indices',tetra+tetra,shell+(np.array(shell)+4).tolist(),
              ok=False,duplicate_vertices=4,coplanar_overlaps=4,self_intersections=16)
        t=time.monotonic()
        v,f=sphere()
        r=audit.scan(v,f,lib)
        assert r['ok'] and abs(r['signed_volume_BU3']/(4*np.pi*.13*.18*.47/3)-1)<.0001,r['issues']
        tests.append(dict(case='ellipsoid',vertices=len(v),triangles=len(f),ok=r['ok'],
                          contacts=r['self_intersections'],elapsed=r['elapsed'],
                          runtime_s=round(time.monotonic()-t,3),peak_MiB=audit.peak_mib()))
    report=dict(scope='Synthetic fixtures only',passed=len(tests),tests=tests)
    (audit.QA/'selftest.json').write_text(json.dumps(report,indent=2)+'\n')
    print('PASS',len(tests),tests[-1])


if __name__=='__main__':
    test()
