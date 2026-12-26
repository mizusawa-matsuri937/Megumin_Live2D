"""Socket/link checks in a new, empty Blender process. No scene or external image is loaded.
1x1 placeholders stand in for the three existing packed image handles in the assembly.
"""
from pathlib import Path
import sys,bpy
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
import complexion
bpy.ops.wm.read_factory_settings(use_empty=True)
for suffix in ('basecolor','normal','rm'):
    bpy.data.images.new('H02_Right_Hand_'+suffix,1,1)
for k in ('neck','hand','skin'):
    m=complexion.make(k)
    assert complexion.make(k)==m
    n=m.node_tree.nodes
    assert all(e.is_valid for e in m.node_tree.links)
    assert len([v for v in n if v.type=='TEX_IMAGE'])==(3 if k=='hand' else 0)
    print(k,'nodes',len(n),'links',len(m.node_tree.links))
assert len(bpy.data.images)==3
assert not bpy.data.objects

