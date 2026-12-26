"""Make a new one-mesh correction and leave every model from E02 and F01 intact."""
import sys,os,gc
sys.dont_write_bytecode=True
sys.path.insert(0,os.path.dirname(__file__))
from studio import *
def build(tag):
 dst=P/'model/Megumin_BaseBody_E02_N01.blend'
 assert not dst.exists()
 base=read(I/'qa/reopened.json')
 s,source,b=load(I)
 raw=np.load(P/'work/neck.npz');v=np.load(P/f'work/{tag}.npz')['v'].astype('f')
 old,ids=raw['v'],raw['ids'];move=(v!=old).any(1);sel=ids[move]
 assert np.array_equal(v[:,2],old[:,2])
 assert old[move,2].min()>.924 and old[move,2].max()<.95
 assert not b.data.has_custom_normals and b.matrix_world.is_identity
 for k,table in [('Basis',b.data.vertices)]+[(k.name,k.data)for k in b.data.shape_keys.key_blocks]:
  a=field(table,'co',3,'f')
  assert np.array_equal(a[ids],old) and sig(a)==base['keys'][k]['full_hash']
  del a
 hashes=use_candidate(b,tag)
 for k in b.data.shape_keys.key_blocks:
  a=field(k.data,'co',3,'f')
  assert sig(a)==hashes[k.name] and np.array_equal(a[ids],v)
  a[sel]=old[move]
  assert sig(a)==base['keys'][k.name]['full_hash']
  del a
 assert np.array_equal(field(b.data.vertices,'co',3,'f')[ids],v)
 triangles=field(b.data.loop_triangles,'vertices',3)
 assert sig(triangles)==base['hashes']['triangles'] and np.array_equal(triangles[raw['faces']],ids[raw['f']])
 del triangles
 report=dict(input=source,selected=tag,hashes=dict(xyz=hashes['surface'],triangles=base['hashes']['triangles']),key_hashes=hashes,
  moved_points=len(sel),max_distance_BU=float(np.linalg.norm(v-old,axis=1).max()),original_z=[float(z) for z in (old[move,2].min(),old[move,2].max())],
  editor_input_sha256=sha(P/f'work/{tag}.npz'),old_local=sha(P/'work/neck.npz'))
 np.savez_compressed(P/'records/neck-delta.npz',ids=sel,old=old[move],new=v[move])
 j=read(I/'records/joints.json')
 j['version']='E02 N01';j['calibration']['surface_sha256']=hashes['surface']
 j['source']='../E02-integrated/records/joints.json'
 save(P/'records/joints.json',j)
 s['E02_input']=BASE;s['E02_joints']=sha(P/'records/joints.json')
 s.name='01  E02 · 标准身体 · N01'
 s['E02']='后颈修订 N01，采用 K 比例和 F01 R2 双足，固定原头颈内接。'
 b['E02_source_surface']=base['hashes']['xyz'];b['E02_surface']=hashes['surface']
 b['N01']='后颈跟随原网格修形。保留原拓扑、原 UV、三套手部姿态与可拆头。'
 info=bpy.data.texts.get('00 · E02 身体使用说明')
 assert info is not None
 info.write('\n\nN01 · 2026-12-21 后颈修正。帧 9 是用户指出的右后 120° 原始机位。相邻目录 index.html 可作修复前后对照。')
 jacket=body.validate_layers(s);assert jacket==base['views']
 assert not bpy.data.libraries and all(i.packed_file for i in bpy.data.images if i.source=='FILE')
 assert body.check_rig(s,True)['ok'] and s.camera['E02']=='front' and bpy.context.view_layer==s.view_layers[0]
 report['joints']=s['E02_joints'];save(P/'records/build.json',report)
 bpy.context.preferences.filepaths.save_version=0
 if hasattr(bpy.context.preferences.filepaths,'file_preview_type'):bpy.context.preferences.filepaths.file_preview_type='NONE'
 gc.collect()
 assert 'FINISHED' in bpy.ops.wm.save_as_mainfile(filepath=str(dst),compress=True,relative_remap=False)
 assert dst.stat().st_size>650000000
 m={'file':dst.name,'sha256':sha(dst),'bytes':dst.stat().st_size,'blender':bpy.app.version_string}
 save(P/'records/model.json',m);print('SAVED',m,flush=True)
if __name__=='__main__':build(sys.argv[-1])
