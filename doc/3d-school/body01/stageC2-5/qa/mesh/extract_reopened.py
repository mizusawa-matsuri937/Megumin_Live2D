"""Read one Blender mesh directly, retaining exact stored vertex and loop order."""
import sys
sys.dont_write_bytecode=True
from pathlib import Path
import bpy
import numpy as np
import json
HERE=Path(__file__).resolve().parent
STAGE=HERE.parents[1]
assert Path(bpy.data.filepath).samefile(STAGE/'model/Megumin_School_C25_Upper.blend')
dst=Path(sys.argv[sys.argv.index('--')+1]).resolve()
assert dst.parent.parent==Path('/private/tmp') and dst.parent.name.startswith('meg-c25.')
assert dst.name.startswith('mesh-check-') and dst.suffix=='.npz' and not dst.exists()
h,=[o for o in bpy.context.scene.objects if o.type=='MESH' and o.name.startswith('C25  |  校服')]
assert not h.modifiers and h.data.shape_keys is None
m=h.data
n=len(m.polygons)
def read(seq,field,cols,dtype):
    z=np.empty((len(seq),cols),dtype)
    seq.foreach_get(field,z.ravel())
    return z
v=read(m.vertices,'co',3,np.float32)
f=read(m.loops,'vertex_index',1,np.int32).reshape(-1,3)
assert len(f)==n==5173784
assert (read(m.polygons,'loop_total',1,np.int32)==3).all()
m=np.array(h.matrix_world,np.float32)
assert np.array_equal(m[:3,:3],np.eye(3)) and np.array_equal(m[3],[0.,0.,0.,1.])
with dst.open('xb') as stream:
    np.savez(stream,verts=v,faces=f,transform=m,starts=np.array(h['face_starts']),name=h.name,version=bpy.app.version_string)
print('Read local carrier',v.shape,f.shape,m[:3,3],flush=True)
