"""Blender-only verification with the two metal slots of the independent test pieces."""
from pathlib import Path
from tempfile import TemporaryDirectory
import os,sys,bpy,numpy as np
sys.dont_write_bytecode=True
D=Path(__file__).resolve().parent
os.environ['C25B_TMP']=str(D)
sys.path[:0]=[str(D),str(D.parent/'src')]
import build, palette, silver

def verify():
    parts={o['belt_part']:o for o in bpy.context.scene.objects if 'belt_part' in o}
    assert set(parts)=={'strap','tab','frame','pin'}
    old={k:tuple(obj.data.materials) for k,obj in parts.items()}
    old_mesh={k:obj.data for k,obj in parts.items()}
    assert silver.apply(parts.values())==2
    assert silver.apply(parts.values())==2
    silver._CACHE.clear()
    for part,obj in parts.items():
        assert obj.data==old_mesh[part]
        source=np.load(D.parent/'belt'/(part+'.npz'))
        z=np.zeros(len(obj.data.polygons),dtype='i')
        obj.data.polygons.foreach_get('material_index',z)
        assert np.array_equal(z, source['zone'])
        if part in ('strap','tab'):
            assert tuple(obj.data.materials)==old[part]
            continue
        for m,k in zip(obj.data.materials,('buckle','buckle_dark'),strict=True):
            assert silver.make(k)==m and m!=palette.make(k)
            assert all(l.is_valid for l in m.node_tree.links)
            bs=next(n for n in m.node_tree.nodes if n.type=='BSDF_PRINCIPLED')
            assert bs.inputs['Emission Strength'].default_value==0.
            assert not any(n.type in {'TEX_IMAGE','TEX_NOISE','CAMERA','FRESNEL','LAYER_WEIGHT','ATTRIBUTE','LIGHT_PATH'} for n in m.node_tree.nodes)
    assert len([m for m in bpy.data.materials if m.get('c25b_finish')=='satin-01'])==2

bpy.ops.wm.read_factory_settings(use_empty=True)
build.hardware()
verify()
with TemporaryDirectory(dir=D) as folder:
    path=str(Path(folder)/'belt.blend')
    bpy.ops.wm.save_as_mainfile(check_existing=False,filepath=path,compress=True)
    bpy.ops.wm.open_mainfile(filepath=path,load_ui=False)
    verify()
print('Verified two satin silver slots, preserved leather and face zones, unchanged geometry, reopen OK')

