"""Sample Tripo's five unedited animation takes. No hand-designed pose rotations."""
import sys,os
sys.path.insert(0,os.path.dirname(__file__));sys.dont_write_bytecode=True
from common import *
from transfer_tripo import imported,align
D=P/'tripo'
def scan():
 bpy.ops.wm.read_factory_settings(use_empty=True)
 s=bpy.context.scene;s.render.fps=24
 f=D/'E03_P2_tests.fbx';assert sha(f)==read(D/'tasks.json')['export_P2_tests']['digest']
 r,m=imported(f)
 c=align(s,r,m);c.hide_render=False
 names=['Hips','LeftArm','LeftForeArm','LeftHand','RightArm','RightForeArm','RightHand','LeftFoot','RightFoot','Head']
 stats={}
 for a in list(bpy.data.actions):
  a.use_fake_user=True
  r.animation_data.action=a
  k=a.name.split('|')[-1].split('.')[0]
  n=int(a.frame_range[1])
  frames=[]
  for i in range(1,n+1):
   s.frame_set(i)
   positions={name:list(r.matrix_world@r.pose.bones['mixamorig:'+name].head)for name in names}
   v=coord(m.evaluated_get(bpy.context.evaluated_depsgraph_get()))
   frames.append(dict(frame=i,**positions,low=v.min(0),high=v.max(0)))
  stats[k]=frames
  print(k,n,'left & right peaks',[np.argmax([q[side+'Hand'][2] for q in frames])+1 for side in ('Left','Right')])
  for q in frames[::max(1,n//9)]:print(q['frame'],np.round([q[key][2]for key in ('Hips','LeftHand','RightHand','Head')]+[q['low'][2],q['high'][2]],3),round(q['Hips'][0],3))
 save(D/'all_motion.json',stats)
 return s,r,m
if __name__=='__main__':scan()
