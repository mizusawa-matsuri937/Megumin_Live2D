from pathlib import Path
import sys
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from common import *
import complexion
assert Path(bpy.data.filepath).samefile(SOURCE)
m=bpy.data.objects[HOST].data;com=complexion
com.add_band(m)
mats={k:com.make(k) for k in ('skin','neck','hand')}
bpy.data.objects['Hand.R  |  H02-S'].data.materials[0]=mats['hand']
groups={k:group(mats[k],k) for k in ('skin','neck')}
for i,v in enumerate(list(m.materials)):
 k=v.get('c25b_kind')
 if k in groups:m.materials[i]=mats[k]
 elif ' / ' in v.name:
  for n in v.node_tree.nodes:
   if n.type=='GROUP' and n.node_tree.name.split()[-1] in groups:n.node_tree=groups[n.node_tree.name.split()[-1]]
probes(W/sys.argv[-1],['front','knees','handR','collar'],6,65)
