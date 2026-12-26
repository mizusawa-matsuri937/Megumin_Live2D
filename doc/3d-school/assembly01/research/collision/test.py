"""Synthetic regression including edge-only distances and a dense-tree brute-force check."""
from geom import Mesh,rot
import numpy as np
f=[[0,1,2]]
a=Mesh([[0,0,0],[0,3,0],[0,0,3]],f)
def tri(p):
    return Mesh(p,f)
b=tri([[-1,1,1],[1,1,1],[1,2,1]])
assert a.check(b)['cross']==1
c=tri([[0,1,1],[0,1.5,1],[0,1,1.5]])
assert a.check(c)['contacts']==1
d=tri([[1,-1,1],[1,2,1],[1,1,.5]])
assert a.check(d)['distance_BU']==1
assert d.xgap(a)['x_gap_BU']==1
assert a.xgap(d)['x_gap_BU']==-1
assert b.xgap(a)['x_gap_BU']==-1
e=tri([[0,2,2],[0,3,3],[0,2,4]])
assert np.isclose(e.check(a)['distance_BU'],2**-.5)
assert e.xgap(a)=={}
g=tri([[1,-2,1],[1,2,1],[2,0,2]])
h=tri([[0,0,-2],[0,0,3],[-3,2,1]])
assert g.check(h)['distance_BU']==1
assert g.xgap(h)['x_gap_BU']==1
g.pose(rot('x',90))
assert np.isclose(g.check(h)['distance_BU'],2**.5)
a1=tri([[0,0,0],[0,-1,0],[0,0,-1]])
assert a.check(a1,ignore_shared=True)['contacts']==0
rng=np.random.default_rng(417)
for dx in [0.,.6,2.]:
    v=rng.random((111,3))
    w=rng.random((87,3))+[dx,0,0]
    m=Mesh(v,np.arange(len(v)).reshape(-1,3));n=Mesh(w,np.arange(len(w)).reshape(-1,3))
    V=[tri(b) for b in v.reshape(-1,3,3)];W=[tri(b) for b in w.reshape(-1,3,3)]
    brute=[p.check(q) for p in V for q in W]
    z=m.check(n)
    assert z['contacts']==sum(t['contacts'] for t in brute)
    assert np.isclose(z['distance_BU'],min(t['distance_BU']for t in brute))
    assert np.isclose(m.xgap(n)['x_gap_BU'],min(p.xgap(q).get('x_gap_BU',np.inf) for p in V for q in W))
    brute_self=sum(p.check(q)['contacts'] for j,p in enumerate(V) for q in V[:j])
    assert m.check(m)['contacts']==brute_self
print('Intersection, distance, gap, refit, self and pair traversals passed')
