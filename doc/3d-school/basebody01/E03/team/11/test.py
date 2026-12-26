"""Smoke, positive-control, and negative-control probes. No Blender access."""
import json,time
from types import SimpleNamespace as NS
import numpy as np
from pathlib import Path
import audit as a
import surface

class Container(dict):
    def __iter__(self):return iter(self.values())

class Vertices(list):
    def foreach_get(self,k,v):v[:]=np.array([getattr(x,k) for x in self]).ravel()

def rigdata():
    bones=Container();pbs=Container()
    for k,r in a.SPEC.items():
        M=np.eye(4);M[:3,:3]=np.array(r['axes_xyz']).T;M[:3,3]=r['head']
        bones[k]=NS(name=k,parent=bones.get(r['parent']),matrix_local=M,
           head_local=np.array(r['head']),tail_local=np.array(r['tail']),
           use_deform=r['deform'],use_connect=r['connected'])
        pbs[k]=NS(name=k,bone=bones[k],parent=pbs.get(r['parent']),matrix=M.copy(),head=np.array(r['head']),
                 tail=np.array(r['tail']),constraints=[],scale=np.ones(3))
    return NS(name='mock',matrix_world=np.eye(4),data=NS(bones=bones,pose_position='POSE'),pose=NS(bones=pbs))

def body_data(rig):
    p=np.array([[0,0,0],[1,0,0],[0,1,0],[0,0,1]],'f')*.02+[.032,0,.622]
    f=np.array([[0,2,1],[0,1,3],[1,2,3],[0,3,2]],'i')
    verts=Vertices([NS(co=x,groups=[NS(group=0,weight=1.)]) for x in p])
    edges=Vertices([NS(vertices=[i,j]) for i in range(4) for j in range(i)])
    mod=NS(type='ARMATURE',name='Armature',object=rig,use_deform_preserve_volume=True,
           use_vertex_groups=True,use_bone_envelopes=False,show_render=True,show_viewport=True,vertex_group='')
    obj=NS(data=NS(vertices=verts,edges=edges),vertex_groups=[NS(name=k) for k in ['pelvis','thigh.L']],
        matrix_world=np.eye(4),modifiers=[mod],parent=None)
    return p.astype('f'),f,obj

def run():
    started=time.monotonic()
    rig=rigdata()
    p,f,obj=body_data(rig)
    data=dict(scope='Synthetic tetrahedra and generated FK specification only. No Blender or model.')
    r=a.audit(rig,obj,identity=False)
    assert r['ok'],r
    data['bones']=r['structure']['bones']
    data['correct_mock']=r['ok']
    rig.pose.bones['thigh.L'].head[0]+=.010
    data['altered_pivot']=a.pose(rig)['issues']
    assert 'max_pivot_delta_BU' in data['altered_pivot']
    rig.pose.bones['thigh.L'].head[0]-=.010
    data['rotations']=[]
    for deg in [0,62,90,147,180,225,270,357]:
        t=np.radians(deg)
        c=np.cos(t);s=np.sin(t)
        R=np.array([[c,-s,0],[s,c,0],[0,0,1]])
        rot=np.eye(4);rot[:3,:3]=R
        pb=rig.pose.bones['pelvis']
        pb.matrix=rot@pb.bone.matrix_local
        report=a.frame_metrics(rig,p,p@R.T,f)
        data['rotations'].append([deg,report['max_edge_ratio'],report['worst_normal_deg'],report['opposed']])
        assert report['opposed']==0 and report['worst_normal_deg']<.01
        assert a.frame_metrics(rig,p,p@R.T,f,stride=3)['faces']==2
        assert a.frame_metrics(rig,p,p@R.T,f,face_ids=[1,2])['faces']==2
    pb.matrix=pb.bone.matrix_local
    flipped=p.copy();flipped[3,2]-=.04
    report=a.frame_metrics(rig,p,flipped,f)
    data['folded_tetrahedron']=report['opposed']
    assert report['opposed']>0
    obj.data.vertices[0].groups=[NS(group=1,weight=.9)]
    obj.data.vertices[2].groups=[]
    data['deliberate_weight_faults']=a.audit(rig,obj,identity=False)['weights']['issues']
    assert {'unweighted','outside_tolerance'}<=set(data['deliberate_weight_faults'])
    a.clear_cache()
    with surface.session() as scan:
        single=scan(p,f);double=scan(np.vstack([p,p+.005]),np.vstack([f,f+4]))
        data['intersections_single_double']=[single['all_intersections'],double['all_intersections']]
        assert data['intersections_single_double']==[0,3]
    data['elapsed_s']=time.monotonic()-started
    print(data)
    (Path(__file__).parent/'unit.json').write_text(json.dumps(data,ensure_ascii=False,allow_nan=False,indent=2)+'\n')
if __name__=='__main__':run()
