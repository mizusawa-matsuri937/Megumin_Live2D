"""Read-only single-process export of all 22 C25C mesh instances for the geometry audit."""
import bpy
import sys, hashlib, json, os
sys.dont_write_bytecode=True
from pathlib import Path
import numpy as np

D=Path(__file__).resolve().parent
SRC=D.parents[1]/'stageC2-5c'
TMP=Path(os.environ['C26_QA_TMP']).resolve()
assert TMP.parent==Path('/private/tmp') and TMP.name.startswith('c26qa.')
assert not (TMP/'mesh.json').exists()

def load(name):return json.loads((SRC/'records'/name).read_text())
def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        while b:=f.read(2**21):h.update(b)
    return h.hexdigest()
def digest(a):return hashlib.sha256(memoryview(np.ascontiguousarray(a)).cast('B')).hexdigest()
def read(seq,key,n,dtype):
    a=np.empty((len(seq),n),dtype=dtype);seq.foreach_get(key,a.ravel());return a

spec=load('reopened.json')
path=Path(bpy.data.filepath)
assert path.samefile(SRC/'model'/spec['file'])
assert sha(path)==spec['sha256']
assert sha(SRC/'records/unchanged.json')==spec['unchanged']
saved=load('unchanged.json')
scene=bpy.context.scene
assert scene.name==spec['scene']
meshes=sorted([ob for ob in scene.objects if ob.type=='MESH'],key=lambda ob:(len(ob.data.polygons),ob.name),reverse=True)
assert len(meshes)==spec['mesh_objects']==22
assert sum(len(ob.data.polygons) for ob in meshes)==spec['triangles']
items=[]
faces={}
for idx,ob in enumerate(meshes):
    m=ob.data
    assert not ob.modifiers and m.shape_keys is None and not ob.hide_render
    matrix=np.array(ob.matrix_world,dtype=np.float64)
    ref=saved['geometry'] if idx==0 else saved['parts'][m.name]
    assert np.array_equal(matrix,saved['host'] if idx==0 else saved['matrices'][ob.name])
    assert len(m.vertices)==ref['vertex_count'] and len(m.polygons)==ref['tri_count']
    assert len(m.loops)==3*len(m.polygons) and np.all(read(m.polygons,'loop_total',1,'i')==3)
    if ref['triangles'] not in faces:
        f=read(m.loops,'vertex_index',1,'i').reshape(-1,3)
        assert digest(f)==ref['triangles']
        filename='f%02d.npy'%idx
        np.save(TMP/filename,f)
        faces[ref['triangles']]=(filename,m.as_pointer())
        del f
    fpath,identity=faces[ref['triangles']]
    if m.as_pointer()!=identity:
        f=read(m.loops,'vertex_index',1,'i')
        assert digest(f)==ref['triangles']
        del f
    p=read(m.vertices,'co',3,'f')
    assert np.isfinite(p).all() and digest(p)==ref['pos']
    # World positions are rounded to the float32 Blender data model after matrix placement.
    # Also record the displacement bound against an unrounded transformed point.
    q=np.empty_like(p);bound=0.
    for start in range(0,len(p),50000):
        rows=slice(start,start+50000)
        exact=p[rows].astype(float)@matrix[:3,:3].T+matrix[:3,3]
        q[rows]=exact
        bound=max(bound,float(np.linalg.norm(q[rows]-exact,axis=1).max()))
    label='p%02d.npy'%idx
    np.save(TMP/label,q)
    rec=dict(id=idx,name=ob.name,data=m.name,triangles=len(m.polygons),vertices=len(m.vertices),
        matrix=matrix.tolist(),determinant=float(np.linalg.det(matrix[:3,:3])),
        local_pos_sha256=ref['pos'],faces_sha256=ref['triangles'],world_sha256=digest(q),
        rounding_bound_BU=bound,minimum=q.min(axis=0).tolist(),maximum=q.max(axis=0).tolist(),
        pos_file=label,face_file=fpath)
    items.append(rec)
    print(idx,ob.name,rec['triangles'],flush=True)
    del p,q
assert sha(path)==spec['sha256']
meta=dict(source=path.name,sha256=spec['sha256'],reference_sha256=spec['unchanged'],
          blender=bpy.app.version_string,scene=scene.name,total_faces=spec['triangles'],objects=items)
(TMP/'mesh.json').write_text(json.dumps(meta,ensure_ascii=False,indent=2)+'\n')
print('Exported',len(items),'objects',sum(p.stat().st_size for p in TMP.glob('*.npy')),'bytes.',flush=True)

