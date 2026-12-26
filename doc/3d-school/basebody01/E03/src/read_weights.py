import sys,os
sys.path.insert(0,os.path.dirname(__file__));sys.dont_write_bytecode=True
from common import *
from transfer_tripo import align,imported
bpy.ops.wm.read_factory_settings(use_empty=True)
r,m=imported(P/'tripo/E03_P2_rig.fbx')
align(bpy.context.scene,r,m)
names=[k.name for k in m.vertex_groups]
v=coord(m);w=np.zeros((len(v),len(names)),'f')
for p in m.data.vertices:
 for g in p.groups:w[p.index,g.group]=g.weight
np.savez(W/'tripo-weights.npz',v=v,f=tri(m.data),w=w,names=names)
for bot,top in [(0.,.35),(.51,.60),(.61,.72),(.729,.815),(.823,.90),(.90,.95)]:
 idx=(v[:,2]>=bot)&(v[:,2]<top)&(abs(v[:,1])<.115)
 print(bot,idx.sum(),[(n[10:],round(float(x),2))for n,x in zip(names,w[idx].max(0))if x>.003])
