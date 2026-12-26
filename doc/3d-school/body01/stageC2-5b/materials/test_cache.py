"""Check real Blender graph links, unchanged inputs, reuse after scene reload and cache clearing."""
from pathlib import Path
import sys,bpy
from tempfile import TemporaryDirectory
sys.dont_write_bytecode=True
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D))
from palette import PALETTE,make,_CACHE
bpy.ops.wm.read_factory_settings(use_empty=True)
with TemporaryDirectory(dir=D) as tmp:
    inventory={}
    for k in PALETTE:
        m=make(k);assert m==make(k)
        _CACHE.clear();assert m==make(k)
        m.use_fake_user=True
        inventory[k]=m.name
        assert all(x.is_valid for x in m.node_tree.links)
        assert not any(x.type in {'TEX_IMAGE','ATTRIBUTE','CAMERA','TEX_NOISE'} for x in m.node_tree.nodes)
    assert len(set(inventory.values()))==22
    assert not bpy.data.objects
    path=str(Path(tmp)/'check.blend')
    bpy.ops.wm.save_as_mainfile(check_existing=False,filepath=path,compress=True)
    bpy.ops.wm.open_mainfile(filepath=path,load_ui=False)
    for k,tag in inventory.items():
        m=make(k)
        assert all(l.is_valid for l in m.node_tree.links)
        assert m.name==tag
    assert len([m for m in bpy.data.materials if m.get('c25b_kind')])==22
print('Verified',len(inventory),'cached materials before and after reopen')

