from pathlib import Path
import sys
sys.dont_write_bytecode=True
D=Path(__file__).resolve().parents[1];sys.path.insert(0,str(D/'src'))
from parts import *
import compare
sys.path.insert(0,str(B/'stageC2-4/src'))
import cameras as legacy
args=sys.argv[sys.argv.index('--')+1:]
bpy.ops.wm.read_factory_settings(use_empty=True)
s=bpy.context.scene;legacy.rig(s);compare.cameras(s)
for name,src in [('core','records/core.npz'),('bridge','fit/bridge.npz')]:
 data=np.load(D/src)
 build(name,data['verts'],data['faces'],data['zone'],['coat','shirt','neck'],None,'Upper')
pieces()
compare.shoot(s,W/args[0],args[1:],9,small=True)
