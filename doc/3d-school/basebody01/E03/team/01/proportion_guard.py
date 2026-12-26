"""Rest-state measurements to call in the *owner's* Blender process.

Reads the currently loaded E03 scene only and returns a serializable report.
This module never opens, saves, edits or changes frames.
"""
from hashlib import sha256
from pathlib import Path
from math import dist,acos,degrees,isfinite
import json

HERE=Path(__file__).resolve().parent
B=json.loads((HERE/'baseline.json').read_text())
REF=B['markers']['xyz']
EPS=B['tolerances']['marker_or_bone_BU']
MEPS=B['tolerances']['matrix_entry']
ALIASES={'pelvis':'pelvis','spine':'lumbar','waist':'spine','chest':'chest',
         'thorax':'upper_chest','neck':'neck_lower','upper_neck':'neck_upper','head':'head'}
for side in '.L','.R':
    for key,name in [('clavicle','clavicle'),('shoulder','upper_arm'),('elbow','forearm'),('wrist','hand'),
                     ('palm','palm'),('hip','thigh'),('knee','shin'),('ankle','foot')]:
        ALIASES[key+side]=name+side
LENGTHS=dict(upper_arm=('shoulder','elbow'),forearm=('elbow','wrist'),
             thigh=('hip','knee'),shin=('knee','ankle'))

def turn(a,b,c):
    d=dist(a,b)*dist(b,c)
    if d<=0: return None
    return degrees(acos(max(-1.,min(1.,sum((y-x)*(z-y) for x,y,z in zip(a,b,c))/d))))

def compare_points(xyz,rest=False):
    """Input is a point mapping in world BU using the N01 key vocabulary."""
    missing=[key for key in ALIASES if key not in xyz]
    invalid=[key for key in ALIASES if key in xyz and (len(xyz[key])!=3 or not all(isfinite(a) for a in xyz[key]))]
    if missing or invalid: return dict(ok=False,missing=missing,invalid=invalid)
    values={}
    angles={}
    errors={}
    offsets={}
    spans={}
    for side in 'LR':
        def p(k):return xyz[k+'.'+side]
        for k,(a,b) in LENGTHS.items():
            length=dist(p(a),p(b))
            values[k+'.'+side]=length
            errors[k+'.'+side]=length-B['segments_BU'][side][k]
        angles[side]=dict(elbow_turn_deg=turn(p('shoulder'),p('elbow'),p('wrist')),
                          knee_turn_deg=turn(p('hip'),p('knee'),p('ankle')))
    if rest:
        offsets={k:dist(xyz[k],REF[k]) for k in ALIASES}
        spans={k:xyz[k+'.L'][1]-xyz[k+'.R'][1] for k in ('shoulder','hip','knee','ankle')}
    peak=max(map(abs,errors.values()))
    pmax=max(offsets.values(),default=0)
    out=dict(ok=peak<=EPS and pmax<=EPS,leg_and_arm_length_BU=values,
             segment_delta_BU=errors,max_delta_BU=peak,spatial_turns=angles)
    if rest:
        out.update(max_pivot_delta_BU=pmax,pivot_deltas_BU=offsets,spans_y_BU=spans)
    return out

def _hash(col,attr,size=1,dtype='i'):
    import numpy as np
    a=np.empty(len(col)*size,dtype)
    col.foreach_get(attr,a)
    return sha256(a).hexdigest()

def _md(m,n):
    return max(abs(float(m[i][j])-float(n[i][j])) for i in range(4) for j in range(4))

def inspect_new_keys(name,mesh,refs,original_hash,rest,test):
    """A previously unkeyed mesh now needs a Basis to support new controls.

    Only a genuine reference key storing the original coordinates may be active.
    A non-reference key named Basis cannot bypass the rest-value check.
    """
    block=mesh.shape_keys
    if block is None: return
    if not refs:
        test(name+'/reference_key',getattr(block.reference_key,'name',None),'Basis')
    for key in block.key_blocks:
        if key.name in refs:continue
        label=name+'/'+key.name
        if not refs and key.name=='Basis':
            is_ref=key==block.reference_key
            test(label+'/reference',is_ref,True)
            test(label+'/coordinates',_hash(key.data,'co',3,'f'),original_hash)
            if rest:test(label+'/value',float(key.value),1.0 if is_ref else 0.0)
        elif rest:test(label+'/value',float(key.value),0.0)

def _source(scene,rest):
    """Original data blocks only. Each digest buffer is released before allocating the next."""
    mesh_ref=B['mesh_reference']
    obj=scene.objects.get(B['body_name'])
    if obj is None: return dict(ok=False,missing=[B['body_name']])
    mismatch=[]
    tests={}
    def test(label,v,expected):
        tests[label]=v
        if v!=expected: mismatch.append(label)
    def digest(label,col,attr,expected,n=1,kind='i'):
        test(label,_hash(col,attr,n,kind),expected)
    m=obj.data
    for k,col in [('vertices',m.vertices),('polygons',m.polygons),('triangles',m.loop_triangles)]:
        test('count/'+k,len(col),mesh_ref['counts'][k])
    digest('body',m.vertices,'co',mesh_ref['hashes']['xyz'],3,'f')
    digest('triangles',m.loop_triangles,'vertices',mesh_ref['hashes']['triangles'],3)
    digest('corners',m.loops,'vertex_index',mesh_ref['corner_indices'])
    for k,hash_ in mesh_ref['uv'].items():
        uv=m.uv_layers.get(k)
        if uv is None: mismatch.append(k)
        else:digest(k,uv.uv,'vector',hash_,2,'f')
    test('UV_active',getattr(m.uv_layers.active,'name',None),'E02 Atlas')
    test('UV_render',[u.name for u in m.uv_layers if u.active_render],['UVMap'])
    for table,attr,n,t in [('fields','value',1,'i'),('nail_channels','vector',3,'f'),('finger','value',1,'f')]:
        fields=mesh_ref[table] if table!='finger' else {'Fingertip detail':mesh_ref['finger']}
        for k,hash_ in fields.items():
            a=m.attributes.get(k)
            if a is None: mismatch.append(k)
            else:digest(k,a.data,attr,hash_,n,t)
    def shape_keys(name,mesh,refs,original_hash):
        keys=mesh.shape_keys.key_blocks if mesh.shape_keys else {}
        for k,(hash_,value) in refs.items():
            key=keys.get(k)
            if key is None: mismatch.append(name+'/'+k)
            else:
                digest(name+'/'+k,key.data,'co',hash_,3,'f')
                if rest: test(name+'/'+k+'/value',float(key.value),value)
        inspect_new_keys(name,mesh,refs,original_hash,rest,test)
    shape_keys('body',m,{k:[v['full_hash'],v['value']] for k,v in mesh_ref['keys'].items()},mesh_ref['hashes']['xyz'])
    for k,v in mesh_ref['keys'].items():
        if m.shape_keys and k in m.shape_keys.key_blocks:
            test(k+'/relative',m.shape_keys.key_blocks[k].relative_key.name,v['relative'])
    for name,ref in B['part_references'].items():
        part=scene.objects.get(name)
        if not part: mismatch.append(name); continue
        geo=part.data
        digest(name+'/xyz',geo.vertices,'co',ref['xyz'],3,'f')
        if 'loops' in ref:
            digest(name+'/corners',geo.loops,'vertex_index',ref['loops'])
            test(name+'/materials',[a.name if a else None for a in geo.materials],ref['materials'])
        shape_keys(name,geo,ref.get('keys',{}),ref['xyz'])
    return dict(ok=not mismatch,mismatch=mismatch,n=len(tests),observed=tests)

def capture(scene,rig,rest=False,source=False,aliases=None):
    """Caller updates the view layer first. No bpy operations. Uses armature-space pose bones."""
    aliases=aliases or ALIASES
    world=rig.matrix_world
    xyz={k:tuple(world@rig.pose.bones[name].head) for k,name in aliases.items() if name in rig.pose.bones}
    result=compare_points(xyz,rest)
    result.update(frame=scene.frame_current,rest=rest)
    bone_errors={}
    matrix_errors={}
    for p in rig.pose.bones:
        bone_errors[p.name]=abs(dist(world@p.head,world@p.tail)-p.bone.length)
        if rest: matrix_errors[p.name]=_md(world@p.matrix,p.bone.matrix_local)
    result.update(bones=len(bone_errors),max_bone_length_error_BU=max(bone_errors.values(),default=None),
                  bad_bones={k:v for k,v in bone_errors.items() if not(isfinite(v) and v<=EPS)})
    result['ok'] &= bool(bone_errors) and not result['bad_bones']
    if rest:
        deltas={}
        for name,ref in B['part_references'].items():
            ob=scene.objects.get(name)
            if ob is not None and 'matrix' in ref:
                deltas[name]=_md(ob.matrix_world,ref['matrix'])
        body=scene.objects.get(B['body_name'])
        if body is not None:
            deltas[B['body_name']]=_md(body.matrix_world,[[int(i==j) for i in range(4)] for j in range(4)])
        result.update(max_bone_matrix_delta=max(matrix_errors.values(),default=None),
                      changed_bones={k:v for k,v in matrix_errors.items() if not(isfinite(v) and v<=MEPS)},
                      checked_object_matrices=len(deltas),
                      max_object_matrix_delta=max(deltas.values(),default=None),
                      changed_objects={k:v for k,v in deltas.items() if not(isfinite(v) and v<=MEPS)})
        result['ok'] &= not result['changed_bones'] and not result['changed_objects']
    if source:
        result['source']=_source(scene,rest)
        result['ok'] &= result['source']['ok']
    return result
