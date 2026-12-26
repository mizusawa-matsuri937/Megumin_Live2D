"""One read-only extraction into per-run scratch. Preserve original mesh ordering and corner UV."""
from pathlib import Path
import bpy,os,numpy as np,hashlib
W=Path(os.environ['C25B_TMP'])
s=bpy.context.scene
o=next(x for x in s.objects if x.name.startswith('C25  |  校服'))
m=o.data
assert len(m.polygons)==5173784
def get(a,k,n,d):
 b=np.empty(len(a)*n,d);a.foreach_get(k,b);return b
co=get(m.vertices,'co',3,'f').reshape(-1,3)
tr=np.array(o.location,'f')
v=co+tr; f=get(m.loops,'vertex_index',1,'i').reshape(-1,3)
uv=get(m.uv_layers.active.data,'uv',2,'f').reshape(-1,3,2)
z=get(m.polygons,'material_index',1,'i')
print('mesh',o.name,len(v),len(f),np.bincount(z),tr,m.has_custom_normals,flush=True)
np.savez(W/'host.npz',verts=v,faces=f,zone=z,uv=uv,local=co,translation=tr)
print('complete',flush=True)
