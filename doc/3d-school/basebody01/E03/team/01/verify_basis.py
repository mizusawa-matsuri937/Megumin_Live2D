"""Small in-memory adapter tests for the new reference-key branch only."""
import numpy as np
from types import SimpleNamespace as Item
import hashlib,json
import proportion_guard as pg

class Points:
    def __init__(self,x):self.a=x
    def __len__(self):return len(self.a)
    def foreach_get(self,attr,out):
        assert attr=='co'
        out[:]=self.a.ravel()

def check(wrong_ref=False,wrong_points=False,rod=0.,basis_value=1.):
    a=np.array([[0,0,1],[0,1,0],[1,0,0]],'f')
    digest=hashlib.sha256(a).hexdigest()
    if wrong_points:a[0,2]+=.01
    ref=Item(name='Basis',data=Points(a),value=basis_value)
    key=Item(name='E03 · rod.R',value=rod)
    block=Item(key_blocks=[ref,key],reference_key=key if wrong_ref else ref)
    missed=[]
    def test(k,x,y):
        if x!=y:missed.append(k)
    pg.inspect_new_keys('Glove.R',Item(shape_keys=block),{},digest,True,test)
    return missed

tests={'reference':check(),'wrong_reference':check(wrong_ref=True),
       'changed_basis':check(wrong_points=True),'nonzero_rod':check(rod=.73),
       'basis_changed_value':check(basis_value=.5)}
assert not tests['reference'] and all(tests[k] for k in tests if k!='reference')
(pg.HERE/'basis_test.json').write_text(json.dumps(dict(scope='Synthetic 3-vertex adapter, not Blender',mismatches=tests),indent=1)+'\n')
print(tests)
