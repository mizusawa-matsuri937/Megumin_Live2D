"""Low-cost isolated preview. Only accessory geometries or selected actual panels."""
import sys
from pathlib import Path
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from build import *
import compare
sys.path.insert(0,str(D.parent/'stageC2-4/src'))
from cameras import rig
args=sys.argv[sys.argv.index('--')+1:]
bpy.ops.wm.read_factory_settings(use_empty=True)
s=bpy.context.scene;rig(s);compare.cameras(s)
hardware()
compare.shoot(s,W/args[0],args[1:],samples=9,small=True)
