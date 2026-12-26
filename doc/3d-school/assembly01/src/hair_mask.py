from pathlib import Path
import sys,bpy,numpy as np
A=Path(__file__).resolve().parents[1];sys.path.insert(0,str(A/'src'))
from probe import D,W
bpy.ops.wm.open_mainfile(filepath=str(D),load_ui=False,use_scripts=False)
s=bpy.data.scenes['D02   |   Chin transition'];s.frame_set(1)
me=next(o for o in s.objects if o.type=='MESH').data
im=next(n.image for n in me.materials[0].node_tree.nodes if n.type=='TEX_IMAGE' and 'Regions' in n.image.name)
uv=np.empty((len(me.loops),2),'f'); me.uv_layers.active.uv.foreach_get('vector',uv.ravel())
fi=np.load(W/'head.npz')['fi'];uv=uv.reshape(-1,3,2)[fi].mean(1)
val=np.empty((im.size[1],im.size[0],4),'f');im.pixels.foreach_get(val.ravel())
u,v=np.floor(uv*im.size).astype(int).T
red=val[v%im.size[1],u%im.size[0],0]
np.save(W/'head_hair.npy',red); print('red', len(red),sum(red>.5),red.min(),red.max())
