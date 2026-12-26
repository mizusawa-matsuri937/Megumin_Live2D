import sys,os;sys.dont_write_bytecode=True;sys.path.insert(0,os.path.dirname(__file__))
from common import *
import skin,audit,proportion_guard as pg
s,b,h=load(W/'binding.blend');r=next(o for o in s.objects if o.type=='ARMATURE')
save(P/'qa/initial_sources.json',pg.capture(s,r,rest=True,source=True))
a=audit.audit(r,b);save(P/'qa/initial_audit.json',a);print('INITIAL',a.keys(),flush=True)
V=field(b.data.vertices)
for p in (0,1,2):
 if p:
  from mathutils import Quaternion
  r.pose.bones['forearm.L'].rotation_quaternion=Quaternion((1,0,0),2.06 if p==1 else 0)
  r.pose.bones['shin.L'].rotation_quaternion=__import__('build_rig').world_local(r,'shin.L',[0,1,0],1.57 if p==1 else 0)
  bpy.context.view_layer.update()
 g=bpy.context.evaluated_depsgraph_get()
 m=b.evaluated_get(g).data
 v=field(m.vertices)
 err=np.linalg.norm(v-V,axis=1)
 q={'positions':np.percentile(err,[0,50,95,99,100]),'body':sig(v),'bones':audit.pose(r)}
 if p==1:q['tri']=audit.frame_metrics(r,V,v,tri(m),stride=4)
 print('POSE',p,q['positions'],flush=True)
 save(P/f'qa/probe_{p}.json',q)
