from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from lab import *
from polish import *
s=source();gpu(s);s.render.use_persistent_data=True
data,adjust=repair(s,.90,.69)
print(data,flush=True)
for i,pair in enumerate([(.90,.69),(1.,.96)],1):
 folder=A/'research'/('trial'+str(i));folder.mkdir(exist_ok=True)
 for q,power in zip(adjust,pair):q.inputs[1].default_value=power
 bpy.context.view_layer.update()
 detail=plate(s,folder/'collar120.png',18,1400)
 for key in ['locksL','napeL','rearL','half_l90','half_front','half_l135']:
  shot=shots()[key];s.frame_set(shot['frame'])
  shoot(s,s.camera,round(shot['w']*.75),round(shot['h']*.75),16,folder/(key+'.png'))
 dump('trial'+str(i)+'.json',dict(collar_shawl=pair,attributes=data,closeup=detail))

