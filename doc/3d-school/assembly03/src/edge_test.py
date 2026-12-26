from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from lab import *
from polish import *
s=source();gpu(s);s.render.use_persistent_data=True
folder=A/'research/boundary'
before=zoom(s,'boots',175,189,.042,680,1040,24,folder/'before.png')
r=motif(s)
after=zoom(s,'boots',175,189,.042,680,1040,24,folder/'candidate.png')
for key in ['boots','legs']:
 shot=shots()[key];s.frame_set(shot['frame'])
 shoot(s,s.camera,shot['w'],shot['h'],shot['samples'],folder/(key+'.png'))
dump('edge_trial.json',dict(before=before,after=after,bias=r))
