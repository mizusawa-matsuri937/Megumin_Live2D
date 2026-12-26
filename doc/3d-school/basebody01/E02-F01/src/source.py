from pathlib import Path
import bpy,sys,numpy as np
F=Path(__file__).resolve().parents[1];E=F.parent/'E02'
sys.dont_write_bytecode=True;sys.path.insert(0,str(E/'src'))
from reopen import openmodel,find
from field import sig,field
s=openmodel();m=find(s,'E02 | K').data;D=np.load(E/'work/master.npz')
v=field(m.vertices,'co',3,'f');f=field(m.loop_triangles,'vertices',3);reg=D['region'];par=D['parent'];assert np.array_equal(v,D['V'])and np.array_equal(f,D['F'])
shoes={};dg=bpy.context.evaluated_depsgraph_get()
for o in s.objects:
 if o.get('E01_layer')not in ('shoes','socks'):continue
 ev=o.evaluated_get(dg);a=ev.data;pts=field(a.vertices,'co',3,'f');mat=np.asarray(ev.matrix_world)
 shoes[o.name+'__v']=(pts@mat[:3,:3].T+mat[:3,3]).astype('f')
 shoes[o.name+'__f']=field(a.loop_triangles,'vertices',3)
np.savez(F/'work/shoes.npz',**shoes)
for side,k,x in [('L',18,1832),('R',28,4584)]:
 face=np.flatnonzero(np.isin(reg,[k-1,k]));src=f[face];ids=np.unique(src);dest=np.full(len(v),-1,'i');dest[ids]=np.arange(len(ids))
 q=D['body_q'][face[::2]//2];idx=field(m.loop_triangles,'polygon_index')[face];assert np.array_equal(face,idx*2+np.arange(len(face))%2)
 np.savez(F/('work/'+side+'.npz'),v=v[ids],ids=ids,f=dest[src],q=dest[q],parent=par[face]-x,faces=face)
print('Exported E02',len(shoes)//2,len(ids),flush=True)
