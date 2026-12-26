import sys,os
from pathlib import Path
sys.dont_write_bytecode=True
E=Path(__file__).resolve().parents[2];sys.path.insert(0,str(E/'src'))
from common import *
from fbx_probe import imported
from transfer_tripo import align
f=P/'tripo/E03_P2_tests.fbx'
assert sha(f)==read(P/'tripo/tasks.json')['export_P2_tests']['digest']
bpy.ops.wm.read_factory_settings(use_empty=True);s=bpy.context.scene;s.render.fps=24
r,o=imported(f);align(s,r,o)
M=np.array(r.matrix_world);out={}
for name,frames in [('walk',range(1,58)),('standing_relax',[48,142])]:
 a=next(a for a in bpy.data.actions if '|'+name in a.name);r.animation_data.action=a
 for i in frames:
  s.frame_set(i)
  pose={}
  for b in r.pose.bones:
   N=np.array(r.matrix_world@b.matrix);B=np.array(r.matrix_world@b.bone.matrix_local)
   pose[b.name[10:]]=dict(x=N[:3,3],R=(N@np.linalg.inv(B))[:3,:3])
  out[name+str(i)]=pose
save(E/'R2/records/source.json',out)
