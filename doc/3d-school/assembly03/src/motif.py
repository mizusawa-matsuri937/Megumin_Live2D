from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from common import *
s=source();o=next(x for x in s.objects if x.type=='MESH' and '红魔校服与腿靴' in x.name)
m=o.data
def read(c,k,w,d='f4'):
 a=np.empty((len(c),w),d);c.foreach_get(k,a.ravel());return a if w>1 else a[:,0]
v=(read(m.vertices,'co',3)@np.array(o.matrix_world)[:3,:3].T+np.array(o.matrix_world)[:3,3]).astype('f4')
f=read(m.loops,'vertex_index',1,'i4').reshape(-1,3);mat=read(m.polygons,'material_index',1,'i4')
assert o.material_slots[35].name.endswith('coat / motif')
keep=mat==35
for _ in range(3):
 touched=np.zeros(len(v),bool);touched[f[keep]]=True;keep=touched[f].any(1)
fi=np.nonzero(keep)[0];ids,rev=np.unique(f[fi].ravel(),return_inverse=True)
d=dict(v=v[ids],ids=ids,f=rev.reshape(-1,3).astype('i4'),fi=fi,mat=mat[fi],names=np.array([sl.name for sl in o.material_slots]),cn=read(m.corner_normals,'vector',3).reshape(-1,3,3)[fi])
for at in m.attributes:
 if at.data_type!='FLOAT':continue
 data=read(at.data,'value',1)
 if at.domain=='POINT':d[at.name]=data[ids]
 elif at.domain=='CORNER':d[at.name]=data.reshape(-1,3)[fi]
print('motif',np.unique(mat[fi],return_counts=True))
np.savez(W/'motif.npz',**d)
