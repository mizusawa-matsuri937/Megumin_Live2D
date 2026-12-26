"""Measure numerical sensitivity to reversing hip-bone Y relative to pelvis.

Neither candidate loads meshes from a character file. One vertex per test
offset is attached to each actual deform bone. Test points remain synthetic.
"""
from pathlib import Path
import sys,json, math
import bpy,numpy as np
from mathutils import Vector, Quaternion
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
sys.dont_write_bytecode=True
import build_rig as B
assert not bpy.data.filepath
base_record=B.records
def variant():
    records=[]
    for d in base_record():
        if d['name'].startswith('thigh.'):
            parent=d['name'].replace('thigh','hip_frame')
            p=np.array(d['head'])
            records.append(dict(name=parent,parent='pelvis',head=p.tolist(),tail=(p+[.025,0,0]).tolist(),
                roll_axis=[0,0,1],deform=False,connected=False,length_BU=.025,group='reference',
                marker=None,label='髋部数字精度对照',local_flex_axis=[1,0,0]))
            d['parent']=parent
        records.append(d)
    return records

def worst(data):
    k=max(data,key=data.get)
    return [k,float(data[k])]
def measure(with_frame):
    B.records=variant if with_frame else base_record
    r=B.create(name='reference' if with_frame else 'direct')
    table=base_record()
    d={b['name']:b for b in table}
    pts=[];groups={}
    for b in table:
        if not b['deform']:continue
        # Tetra-like landmarks on the joint, along the shaft and near both sides.
        origin=np.array(b['head'])
        end=np.array(b['tail'])
        basis=np.array(b['axes_xyz'])
        radius=min(.020,b['length_BU']*.20)
        g=[]
        for center in (origin,.5*(origin+end),end):
            for x,z in ((0,0),(-1,0),(1,0),(0,-1),(0,1)):
                g.append(len(pts))
                pts.append(center+radius*(x*basis[0]+z*basis[2]))
        groups[b['name']]=g
    mesh=bpy.data.meshes.new('test')
    mesh.from_pydata(np.array(pts).tolist(),[],[])
    mesh.update()
    ob=bpy.data.objects.new('test',mesh)
    bpy.context.scene.collection.objects.link(ob)
    for k,ids in groups.items():
        ob.vertex_groups.new(name=k).add(ids,1.,'REPLACE')
    src=np.array(pts,dtype=np.float32)
    mod=ob.modifiers.new('Skin check','ARMATURE')
    mod.object=r
    mod.use_vertex_groups=True
    mod.use_bone_envelopes=False
    def evaluate():
        bpy.context.view_layer.update()
        now=ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
        p=np.empty_like(src)
        now.data.vertices.foreach_get('co',p.ravel())
        return p
    bones=r.data.bones
    M={n:np.array(b.matrix_local) for n,b in bones.items() if n in d and b.use_deform}
    out=dict(orthogonality=worst({n:abs(p[:3,:3].T@p[:3,:3]-np.eye(3)).max() for n,p in M.items()}),
             axes=worst({n:abs(p[:3,:3]-np.array(d[n]['axes_xyz']).T).max() for n,p in M.items()}),
             test_points=len(pts))
    for key,dq in (('linear',False),('dq',True)):
        mod.use_deform_preserve_volume=dq
        p0=evaluate()
        stat={}
        for i in (.5,1.,0.):
            for s in 'LR':
                for n,angle in [('thigh',90.),('shin',120.),('foot',20.),('ball',12.),('toes',8.)]:
                    name=n+'.'+s
                    r.pose.bones[name].rotation_quaternion=B.functional(r,name,math.radians(angle*i))
            p=evaluate()
            lengths={n:r.pose.bones[n].length for n in M if n in d}
            sizes={n:np.linalg.norm(p[ids][10]-p[ids][0]) for n,ids in groups.items()}
            stat[str(i)]={'length_BU':worst({n:abs(lengths[n]-d[n]['length_BU']) for n in lengths}),
                          'skin_length_BU':worst({n:abs(sizes[n]-d[n]['length_BU']) for n in sizes})}
        delta=np.linalg.norm(src-p0,axis=1)
        out[key]=dict(rest_skin_BU=worst({n:max(delta[ids]) for n,ids in groups.items()}),
                     rest_mean_BU=float(np.mean(delta)),reset_BU=float(np.max(abs(p-p0))),samples=stat)
    return out
report={'direct_parent_pelvis':measure(False),'intermediate_hip_frame':measure(True)}
(HERE/'pivot_trial.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(report))
