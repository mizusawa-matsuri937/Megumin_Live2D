"""Run inside Blender in read-only background mode. No mesh data or scene is saved."""
import sys
sys.dont_write_bytecode=True
from pathlib import Path
import bpy
import numpy as np
import hashlib,json,os
D=Path(__file__).resolve().parent
STAGE=D.parent
W=Path(os.environ.get('C25B_TMP','/private/tmp/meg-c25b.iFsuDe'))
def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as stream:
        while block:=stream.read(2097152):h.update(block)
    return h.hexdigest()
def digest(a):return hashlib.sha256(memoryview(np.ascontiguousarray(a)).cast('B')).hexdigest()
def load(name):return json.loads((D/name).read_text())
def read(seq,key,dim,kind):
    v=np.empty((len(seq),dim),kind)
    seq.foreach_get(key,v.ravel())
    return v

def main():
    path=Path(bpy.data.filepath)
    assert path.samefile(STAGE/'model/Megumin_School_C25B.blend')
    h=sha(path)
    world=load('final_world_30212063ebc0.json')
    local=load('final_local_6ba577fe7158.json')
    assert world['inputs']['fit/patch.npz']==local['inputs']['fit/patch.npz']
    assert all(sha(STAGE/k)==v for k,v in world['inputs'].items())
    carrier=json.loads((STAGE/'records/carrier.json').read_text())
    assert carrier['host_sha256']==world['C25_blend']
    ob=bpy.context.scene.objects['C25B  |  红魔校服与腿靴']
    assert ob.type=='MESH' and not ob.modifiers and ob.data.shape_keys is None
    matrix=np.asarray(ob.matrix_world,dtype='f')
    assert np.array_equal(matrix[:3,:3],np.eye(3)) and np.array_equal(matrix[3],[0,0,0,1])
    m=ob.data
    p=read(m.vertices,'co',3,'f')
    f=read(m.loops,'vertex_index',1,'i').reshape(-1,3)
    assert np.all(read(m.polygons,'loop_total',1,'i')==3)
    assert len(f)==carrier['triangles']==5199434 and len(p)==carrier['vertices']==2636464
    expected=world['join']
    q=p+matrix[:3,3]
    xyz=digest(q);xyz_local=digest(p);fid=digest(f)
    assert fid==expected['triangles_sha256']==local['join']['triangles_sha256']
    assert xyz==expected['actual_xyz_sha256'] and xyz_local==local['join']['actual_xyz_sha256']
    print('Saved carrier XYZ (local/world) and face array match both full SAT runs.',flush=True)
    zones=read(m.polygons,'material_index',1,'i').ravel()
    region=read(m.attributes['Uniform region'].data,'value',1,'i').ravel()
    with np.load(STAGE/'records/mix.npz',allow_pickle=False) as mix:
        material_ids_match_mix=bool(np.array_equal(zones,mix['assigned']))
    assert material_ids_match_mix
    uv=read(m.uv_layers.active.data,'uv',2,'f').reshape(-1,3,2)
    assert np.isfinite(uv).all()
    scratch=W/'assembled.npz'
    eq=None
    if scratch.is_file():
        with np.load(scratch,allow_pickle=False) as a:
            eq=dict(co=np.array_equal(p,a['co']),offset=np.array_equal(matrix[:3,3],a['offset']),
                    faces=np.array_equal(f,a['faces']),uniform_region=np.array_equal(region,a['zone']),
                    corner_uv=np.array_equal(uv,a['uv']))
        print('Scratch comparison',eq,flush=True)
    # Independent direct degeneracy test on the in-memory coordinates.
    with np.load(STAGE/'fit/patch.npz',allow_pickle=False) as patch:
        kept=np.ones(carrier['source_faces'],bool);kept[patch['removed']]=False
    retained=np.flatnonzero(kept)
    assert len(retained)==5131621
    results={}
    for label,coords,diagnosis in [('local',p,local),('world_float32',q,world)]:
        deg=[]
        for i in range(0,len(f),80000):
            x,y,z=coords[f[i:i+80000].T].astype(float)
            deg.extend((i+np.flatnonzero((np.cross(y-x,z-x)==0).all(1))).tolist())
        check=diagnosis['body_self']
        assert len(deg)==74 and max(deg)<len(retained)
        assert retained[deg].tolist()==check['original_degenerates_retained']
        assert not check['new_body_degenerates'] and check['all_abnormal_pairs_match_host']
        pairs=check['self']['examples']['strict_crossing']['largest_bbox_pairs']
        assert all(np.array_equal(retained[item['face_ids']],[g['face'] for g in item['source_faces']]) for item in pairs)
        results[label]=dict(zero_area_faces=deg,inherited_zero_count=len(deg),new_zero_count=0,
           strict_crossing_count=check['self']['abnormal_pairs'],witness_face_ids=[v['face_ids'] for v in pairs],
           witness_C25_face_ids=[retained[v['face_ids']].tolist() for v in pairs])
    assert sha(path)==h
    result=dict(file=path.name,sha256=h,blender=bpy.app.version_string,object=ob.name,
          vertices=len(p),triangles=len(f),retained_triangles=len(retained),patch_triangles=len(f)-len(retained),
          matrix_world=matrix.tolist(),local_xyz_sha256=xyz_local,world_xyz_f32_sha256=xyz,triangles_sha256=fid,
          material_ids_match_mix=material_ids_match_mix,uniform_region_i32_sha256=digest(region),material_ids_i32_sha256=digest(zones),corner_uv_f32_sha256=digest(uv),
          comparison_to_assembled_npz=eq,source_comparison=results,
          method='Read local coordinates, all triangle indices, and object matrix directly from .blend in memory. Directly recount zero-area faces. Both full exact SAT reports use identical arrays by SHA-256.')
    dest=D/('reopened_'+h[:12]+'.json')
    dest.write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n')
    print('Verified',h,dest.name,flush=True)
if __name__=='__main__':main()

