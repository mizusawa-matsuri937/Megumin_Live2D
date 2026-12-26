"""Independent Blender sandbox. No blend file input or character meshes."""
from pathlib import Path
import sys,json,math
import numpy as np
import bpy
from mathutils import Matrix,Vector,Quaternion
HERE=Path(__file__).resolve().parent
sys.dont_write_bytecode=True
sys.path.insert(0,str(HERE))
import build_rig as B

assert bpy.data.filepath=='', 'Only invoke with --background --factory-startup'
scene=bpy.context.scene
J=json.loads((HERE.parents[2]/'E02-neck/records/joints.json').read_text())
spec=B.records()
specs={d['name']:d for d in spec}
rig=B.create()
bones=rig.data.bones
poses=rig.pose.bones
assert len(bones)==len(spec)
rest={}
all_err=[]
for d in spec:
    n=d['name']; b=bones[n]
    assert (b.parent.name if b.parent else None)==d['parent']
    assert b.use_deform==d['deform'] and b.use_connect==d['connected']
    assert b.use_inherit_rotation and b.inherit_scale=='FULL'
    assert np.linalg.det(np.array(b.matrix_local)[:3,:3])>.99998
    assert not poses[n].constraints
    m=np.array(b.matrix_local)
    rest[n]=m
    all_err.append([
        np.linalg.norm(np.array(b.head_local)-d['head']),
        np.linalg.norm(np.array(b.tail_local)-d['tail']),
        abs(m[:3,:3]-np.array(d['axes_xyz']).T).max(),
        abs(d['length_BU']-b.length)])
stats={'version':bpy.app.version_string,'bones':len(bones),
       'max_errors':dict(zip(['head_BU','tail_BU','axis_matrix','bone_length_BU'],map(float,np.max(all_err,axis=0))))}
assert max(stats['max_errors'].values())<2.e-5,stats

def empty(name):
    o=bpy.data.objects.new(name,None)
    scene.collection.objects.link(o)
    return o

# Reconstruct the original local reference frames. Each stand-in empty is
# parented as the N01 wire proxy at the corresponding socket; its actual mesh
# is not required to check the world transform of a Child Of constraint.
markers={}
worlds={}
for k,d in J['joints'].items():
    o=empty('test.P.'+k)
    markers[k]=o
    r=Matrix(np.array(d['axes_xyz']).T.tolist()).to_4x4()
    r.translation=d['xyz']
    worlds[k]=r
    if d['parent']:
        o.parent=markers[d['parent']]
        o.matrix_basis=worlds[d['parent']].inverted()@r
    else:o.matrix_basis=r
proxies={}
for p in J['proxies']:
    o=empty('test.C.'+p['key'])
    o['E01_kind']='proxy'
    o['E01_key']=p['key']
    o.parent=markers[p['parent']]
    proxies[p['key']]=o
bpy.context.view_layer.update()
original={k:np.array(o.matrix_world) for k,o in proxies.items()}
mapping=B.attach_proxies(rig)
B.attach_proxies(rig)
assert all(len(o.constraints)==1 for o in proxies.values())
init={n:np.array(p.matrix) for n,p in poses.items()}
stats['pose_rest_max']=float(max(np.max(abs(init[n]-m)) for n,m in rest.items()))
stats['proxy_count']=len(proxies)
assert stats['pose_rest_max']<2e-5

def unit(v):return v/np.linalg.norm(v)

def rotate(axis,deg):
    a,b,c=unit(axis)
    M=np.array([[0,-c,b],[c,0,-a],[-b,a,0]])
    t=math.radians(deg)
    return np.eye(3)+math.sin(t)*M+(1-math.cos(t))*M@M

def sample(label,actions,shift):
    # local rotation via Blender. Reference independently composed in world
    # space via Rodrigues' formula and pivots supplied by bones.json.
    for p in poses:
        p.rotation_quaternion=Quaternion()
        p.location=(0,0,0)
    poses['root'].location=shift
    matrices={}
    for d in spec:
        name=d['name']
        ref=matrices[d['parent']].copy() if d['parent'] else np.eye(4)
        if name=='root':
            ref[:3,3]+=shift
        M=np.eye(4)
        if name in actions:
            axis,deg=actions[name]
            if axis=='flex':
                poses[name].rotation_quaternion=B.functional(rig,name,math.radians(deg))
                world_axis=np.array(d['axes_xyz']).T@np.array(d['local_flex_axis'])
            else:
                poses[name].rotation_quaternion=B.world_local(rig,name,axis,math.radians(deg))
                world_axis=np.array(axis)
            M[:3,:3]=rotate(world_axis,deg)
            p=np.array(d['head'])
            M[:3,3]=p-M[:3,:3]@p
        matrices[name]=ref@M
    bpy.context.view_layer.update()
    result=dict(step=label)
    vals=[]
    for p in poses:
        n=p.name
        M=matrices[n]@rest[n]
        actual=np.array(p.matrix)
        a=actual[:3,:3]
        vals.append([abs(a-M[:3,:3]).max(),np.linalg.norm(actual[:3,3]-M[:3,3]),
            abs(p.length-specs[n]['length_BU']),abs(a.T@a-np.eye(3)).max(),abs(np.linalg.det(a)-1)])
    result.update(dict(zip(('axis','position_BU','length_BU','orthogonality','det_error'),map(float,np.max(vals,axis=0)))))
    result['proxy_world_matrix']=float(max(abs(np.array(o.matrix_world)-matrices[mapping[k]]@original[k]).max()
                               for k,o in proxies.items()))
    result['marker_position_BU']=float(max(np.linalg.norm(np.array(o.matrix_world)[:3,3]-J['joints'][k]['xyz']) for k,o in markers.items()))
    assert max(v for k,v in result.items() if k!='step')<2e-5,result
    return result

run=[]
run.append(sample('rest',{},(0.,0.,0.)))
for i in (-60,-30,0,30,60):
    actions={}
    for s in ('.L','.R'):
        axis=specs['forearm'+s]['axes_xyz'][1]
        actions['twist'+s]=(axis,i)
        actions['hand'+s]=(axis,i)
    run.append(sample('twist_'+str(i),actions,(0.,0.,0.)))
for t in (.25,.5,.75,1.,.5,0.):
    actions={}
    for n,d in specs.items():
        if not d['deform']:continue
        stem=n.split('.')[0]
        deg={'forearm':130,'upper_arm':75,'thigh':90,'shin':120,'hand':20,'chest':8,
             'lumbar':8,'foot':-18,'ball':7.2,'toes':10.8,'index':58,'middle':53,'ring':54,
             'pinky':52,'head':10}.get(stem,4.)
        actions[n]=('flex',t*deg)
    run.append(sample('fk_stress_'+str(t),actions,(.01*t,-.04*t,.023*t)))
run.append(sample('reset',{},(0.,0.,0.)))
stats['returned_max_matrix_difference']=float(max(abs(np.array(poses[n].matrix)-init[n]).max() for n in init))
assert stats['returned_max_matrix_difference']==0.
stats['tolerance']=2e-5
stats['scope']='Blender 空场景。真实骨架 FK 与 18 个代理原点的绑定矩阵，未加载角色表面。组合角度用于检查骨架数学，未检测网格和物理接触。'
stats['samples']=run
(HERE/'fk_check.json').write_text(json.dumps(stats,ensure_ascii=False,indent=2)+'\n')
print(stats['max_errors'],stats['pose_rest_max'],stats['returned_max_matrix_difference'])
print({k:max(v[k] for v in run) for k in run[0] if k!='step'})
