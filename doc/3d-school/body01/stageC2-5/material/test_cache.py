"""Verify saved material reuse in Blender. Uses an empty temporary test scene."""
import bpy,sys
from pathlib import Path
from tempfile import TemporaryDirectory
D=Path(__file__).resolve().parent
sys.dont_write_bytecode=True
sys.path.insert(0,str(D))
from fabric import PALETTE,make
bpy.ops.wm.read_factory_settings(use_empty=True)
with TemporaryDirectory(dir=D) as scratch:
    out=str(Path(scratch)/'cache_check.blend')
    names={}
    for k in PALETTE:
        m=make(k)
        names[k]=m.name
        m.use_fake_user=True
    assert not bpy.data.objects
    bpy.ops.wm.save_as_mainfile(filepath=out,compress=True,check_existing=False)
    bpy.ops.wm.open_mainfile(filepath=out,load_ui=False)
    for k in PALETTE:
        mat=make(k);assert mat.name==names[k]
        assert all(x.is_valid for x in mat.node_tree.links)
    assert len([x for x in bpy.data.materials if x.get('c25_kind')])==13
print('All 13 material names and links preserved across reopening, no duplicate material.')

