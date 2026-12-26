"""Compare Blender scale inheritance modes with unit scales locked."""
from pathlib import Path
import json,sys,bpy,numpy as np
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
sys.dont_write_bytecode=True
import build_rig as B
assert not bpy.data.filepath
r=B.create()
table=B.records()
d={b['name']:b for b in table}
def worst(data):
    k=max(data,key=data.get)
    return [k,float(data[k])]
out={}
for mode in ('NONE','FULL','FIX_SHEAR','ALIGNED','AVERAGE'):
    for b in r.data.bones:
        b.inherit_scale=mode
    bpy.context.view_layer.update()
    rest={n:np.array(b.matrix_local) for n,b in r.data.bones.items()}
    pose={n:np.array(b.matrix) for n,b in r.pose.bones.items()}
    length={n:np.linalg.norm(b.tail-b.head) for n,b in r.pose.bones.items()}
    out[mode]=dict(
        rest_pose=worst({n:abs(pose[n]-rest[n]).max() for n in pose}),
        delta_identity=worst({n:abs(pose[n]@np.linalg.inv(rest[n])-np.eye(4)).max() for n in pose}),
        endpoint=worst({n:np.linalg.norm(pose[n][:3,3]-d[n]['head']) for n in pose}),
        length=worst({n:abs(length[n]-d[n]['length_BU']) for n in pose}),
        orthogonality=worst({n:abs(p[:3,:3].T@p[:3,:3]-np.eye(3)).max() for n,p in pose.items()}))
for k,v in out.items():
    print(k, v)
(HERE/'precision.json').write_text(json.dumps(out,indent=2)+'\n')
