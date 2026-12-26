"""Extract only the front drape, preserving source face IDs and UV-split positions."""
import bpy,numpy as np,json,hashlib,sys,os
from pathlib import Path
sys.dont_write_bytecode=True
D=Path(__file__).resolve().parents[1];W=Path(os.environ['C25C_TMP'])
B=D.parent/'stageC2-5b'
s=bpy.context.scene
ob=next(o for o in s.objects if o.name.startswith('C25B  |  红魔校服'));m=ob.data
def data(seq,attr,n,dt):
 a=np.empty(len(seq)*n,dt);seq.foreach_get(attr,a);return a
p=data(m.vertices,'co',3,'f').reshape(-1,3)+np.array(ob.location,dtype='f')
f=data(m.loops,'vertex_index',1,'i').reshape(-1,3)
z=data(m.attributes['Uniform region'].data,'value',1,'i')
mat=data(m.polygons,'material_index',1,'i')
w=data(m.attributes['Dye blend'].data,'value',1,'f').reshape(-1,3)
print('materials',list(enumerate([a.name for a in m.materials])),flush=True)
j=(abs(p[:,1])<.062)&(p[:,0]>.008)&(p[:,2]>.507)&(p[:,2]<.686)
t=np.flatnonzero(j[f].any(1))
i,ff=np.unique(f[t].ravel(),return_inverse=True)
np.savez(W/'front.npz',ids=t,old=i,verts=p[i],faces=ff.reshape(-1,3),zone=z[t],mat=mat[t],w=w[t])
print('selected',len(t),np.bincount(z[t]),flush=True)
sys.path.insert(0,str(B/'src'));import compare
compare.shoot(s,D/'review/before',['waist_clay'],samples=14)
