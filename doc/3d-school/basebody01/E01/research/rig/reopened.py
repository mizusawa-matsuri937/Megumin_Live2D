"""Read-only checks in the model that the caller already opened.

runpy.run_path(str(E/'research/rig/reopened.py'))['check'](scene)
The return value is plain JSON. No file, scene or selection state is changed.
"""
from pathlib import Path
from collections import Counter
import hashlib,json
import numpy as np
HERE=Path(__file__).resolve().parent
E=HERE.parents[1]
def sha(a):
    return hashlib.sha256(np.ascontiguousarray(a).view(np.uint8)).hexdigest()

def _mesh(d):
    a=np.asarray(d['sections']);n=int(d['segments']);u,v=np.array([d['axis_u'],d['axis_v']])
    q=np.arange(n)*(np.pi*2/n); cs=np.cos(q); sn=np.sin(q)
    p=a[1:-1,:3,None]+u[:,None]*cs*a[1:-1,3,None,None]+v[:,None]*sn*a[1:-1,4,None,None]
    return np.vstack([a[0,:3],p.transpose(0,2,1).reshape(-1,3),a[-1,:3]])

def _world(obj,depth=0):
    assert depth<128,'cycle in E01 hierarchy'
    m=np.asarray(obj.matrix_basis)
    if obj.parent is None:return m
    return _world(obj.parent,depth+1)@np.asarray(obj.matrix_parent_inverse)@m

def _attribute(obj,k):
    a=obj.data.attributes[k]
    assert a.domain=='FACE' and a.data_type=='INT'
    out=np.empty(len(obj.data.polygons),'i')
    a.data.foreach_get('value',out)
    return out

def _co(obj):
    a=np.empty(3*len(obj.data.vertices),'f')
    obj.data.vertices.foreach_get('co',a)
    return a.reshape(-1,3)

def check(scene):
    r=json.loads((E/'records/joints.json').read_text())
    j=r['joints']
    proxies={v['key']:v for v in r['proxies']}
    p=lambda key:np.array(j[key]['xyz'])
    seen=set();counts=Counter(); det=[];pos=[];angle=[];materials=[]
    for obj in scene.objects:
        kind=obj.get('E01_kind')
        if kind not in ('marker','link','proxy'):continue
        key=obj['E01_key']
        assert (kind,key) not in seen
        seen.add((kind,key)); counts[kind]+=1
        assert obj.hide_render and not obj.modifiers and not obj.constraints and obj.animation_data is None
        world=_world(obj)
        det.append(float(np.linalg.det(world[:3,:3])))
        assert min(obj.scale)>.99999 and obj.parent_type=='OBJECT'
        parent=proxies[key]['parent'] if kind=='proxy' else j[key]['parent']
        assert (obj.parent.get('E01_key') if obj.parent else None)==parent
        if kind=='marker':
            assert obj.type=='EMPTY'
            pos.append(float(np.linalg.norm(world[:3,3]-p(key))))
            angle.append(float(abs(world[:3,:3]-np.asarray(j[key]['axes_xyz']).T).max()))
        elif kind=='link':
            assert obj.type=='CURVE'
            line=np.array([world@np.asarray(a.co) for a in obj.data.splines[0].points])[:,:3]
            pos.append(float(np.linalg.norm(line-np.asarray([p(parent),p(key)]),axis=1).max()))
        else:
            assert obj.type=='MESH'
            m=proxies[key]
            assert len(obj.data.polygons)==m['triangles'] and len(obj.data.vertices)==m['vertices']
            w=_co(obj)@world[:3,:3].T+world[:3,3]
            pos.append(float(np.linalg.norm(w-_mesh(m),axis=1).max()))
            f=np.asarray([list(t.vertices) for t in obj.data.polygons])
            a,b,c=w[f].transpose(1,0,2)
            volume=float((a*np.cross(b,c)).sum()/6.)
            assert abs(volume/m['signed_volume_BU3']-1)<.00005
    assert counts==Counter(marker=len(j),link=len(j)-1,proxy=len(proxies))
    assert max(pos)<.000002 and max(angle)<2.e-5 and min(det)>.99998
    cov=json.loads((HERE/'coverage.json').read_text())
    maps={}
    for mode in ('K','S'):
        rows=[o for o in scene.objects if o.type=='MESH' and o.name.startswith('E01.'+mode)]
        ref=cov[mode]
        bs=[o for o in rows if o.data.attributes.get('E01 Region') is not None]
        if not bs:continue
        assert len(bs)==1
        body=bs[0]
        faces=np.asarray([list(t.vertices) for t in body.data.polygons],'i')
        assert sha(_attribute(body,'E01 Region'))==ref['cage']['region_sha256']
        assert sha(faces)==ref['cage']['faces_sha256']
        assert sha(_co(body))==ref['cage']['vertex_sha256']
        samples=np.load(HERE/f'masks_{mode}.npz')
        pieces={}
        for ob in rows:
            if ob.data.attributes.get('Cage Face') is None:continue
            attr=_attribute(ob,'Cage Face')
            key=next(k for k,v in ref['pieces'].items() if v['face_map_sha256']==sha(attr))
            assert np.array_equal(attr,samples[key+'_cage_face'])
            assert np.array_equal(_co(ob),samples[key+'_control_vertices'])
            assert np.array_equal(np.array([list(t.vertices) for t in ob.data.polygons]),samples[key+'_control_faces'])
            pieces[key]=len(attr)
        samples.close()
        assert set(pieces)=={'shirt','shorts'}
        maps[mode]=dict(body=len(faces),pieces=pieces)
    assert 'K' in maps
    return dict(ok=True,objects=dict(counts),all_hidden_from_render=True,
        world_reconstructed_from_local_parent_chain=True,max_position_error_BU=max(pos),
        max_axes_error=max(angle),min_transform_determinant=min(det),max_transform_determinant=max(det),
        rest_regions_and_cage_faces=maps)
