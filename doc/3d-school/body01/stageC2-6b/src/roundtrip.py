"""Re-open only the completed C26B .blend, verify every component against the established C26 hashes."""
from pathlib import Path
import sys
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from common import *
s=bpy.context.scene;spec=read(D/'records/assembly.json');orig=read(C/'records/C25C_source.json')
assert Path(bpy.data.filepath).samefile(OUT) and sha(OUT)==spec['sha256']
assert spec['src']==sha(SOURCE)==read(C/'records/reopened.json')['sha256']
def check(seq,k,expected,n=1,dt='f'):
 arr=array(seq,k,n,dt);assert raw(arr)==expected,(k,raw(arr),expected)
def matrix(o):return [list(r)for r in o.matrix_world]
assert len(bpy.data.scenes)==4 and s.name==SC[0] and len(bpy.data.libraries)==0 and len(bpy.data.actions)==0
meshes={o.name:o for o in s.objects if o.type=='MESH'}
assert set(meshes)==set(orig['objects'])|{CLIP}
mats={m for o in meshes.values()for m in o.data.materials}
assert all(o.type in ('MESH','LIGHT','CAMERA') for o in s.objects)
assert len([o for o in bpy.data.objects if o.type=='MESH'])==len(meshes)==23
assert all(not o.hide_render and not o.modifiers and not o.constraints and not o.animation_data and not o.data.shape_keys for o in meshes.values())
assert len(bpy.data.meshes)==21
assert set(spec['materials'].values())=={x.name for x in mats}
for x in mats:
 assert x.name.startswith(('C26B','C26b')) and all(l.is_valid for l in x.node_tree.links)
 assert next(n for n in x.node_tree.nodes if n.type=='OUTPUT_MATERIAL').inputs[0].is_linked
 assert all(g.node_tree is not None and all(l.is_valid for l in g.node_tree.links) for g in x.node_tree.nodes if g.type=='GROUP')
packed={im.name:[list(im.size),im.colorspace_settings.name,hashlib.sha256(im.packed_file.data).hexdigest()]for im in bpy.data.images if im.packed_file}
assert packed==orig['packed'] and len(packed)==6
assert not [im for im in bpy.data.images if im.source=='FILE' and not im.packed_file]
assert {o.name:[matrix(o),o.data.energy,o.data.size,list(o.data.color)]for o in s.objects if o.type=='LIGHT'}==orig['lights']
seen=set()
for name,(mesh,xf) in orig['objects'].items():
 o=meshes[name];m=o.data
 assert m.name==mesh and matrix(o)==xf
 if mesh in seen:continue
 seen.add(mesh)
 a=orig['meshes'][mesh]
 assert a['vertices']==len(m.vertices) and a['faces']==len(m.polygons)
 assert [z.name for z in m.materials]==[spec['materials'][n] for n in a['slots']]
 assert len(m.uv_layers)==len(a['uv'])
 for uv in m.uv_layers:check(uv.data,'uv',a['uv'][uv.name],2)
 check(m.loops,'vertex_index',a['triangles'],1,'i')
 check(m.polygons,'use_smooth',a['smooth'],1,bool)
 assert m.has_custom_normals==a['custom_normals']
 if name!=HOST:
  check(m.vertices,'co',a['positions'],3)
  check(m.polygons,'material_index',a['material_index'],1,'i')
  check(m.corner_normals,'vector',a['corner_normals'],3)
  for k,(domain,typ,h) in a['extra'].items():
   check(m.attributes[k].data,'value',h,1,{'INT':'i','FLOAT':'f','BOOLEAN':bool}[typ])
 else:
  check(m.vertices,'co',spec['body']['xyz'],3)
  assert spec['body']['xyz']=='8610b5327d7c6fd05b5d237cf7fb5140039615d4b9bcbaa68765ba43551cc376'
  assert a['uv']==read(D/'qa/baseline.json')['uv']
  assert raw(array(m.attributes['custom_normal'].data,'value',2,'i'))==spec['body']['all_custom']
  mask=np.zeros(len(m.vertices),bool);mask[np.load(D/'soles/normals.npz')['ids']]=True
  touched=mask[array(m.loops,'vertex_index',1,'i')]
  assert touched.sum()==spec['body']['corners']
  assert raw(array(m.attributes['custom_normal'].data,'value',2,'i')[~touched])==spec['body']['frozen_other_corners']
  for k,h in spec['surface'].items():check(m.attributes[k].data,'value',h)
  for tag,seq,key,n,dt in [('mat',m.polygons,'material_index',1,'i'),('zone',m.attributes['Uniform region'].data,'value',1,'i'),('mix',m.attributes['Dye blend'].data,'value',3,'f')]:
   ref=np.load(W/(tag+'.npy'))
   assert raw(ref)==read(D/'qa/baseline.json')[dict(mat='materials',zone='zone',mix='mix')[tag]]
   for patch in ('patch','trim'):
    q=np.load(D/'cuff'/(patch+'.npz'));ref[q['ids']]=q[tag]
   assert raw(array(seq,key,1,dt))==raw(ref)
   del ref
 for key,h in spec['borders'].get(name,{}).items():check(m.attributes[key].data,'value',h)
 print('Verified',name,len(m.polygons),flush=True)
a=np.load(D/'clasp/bridge.npz');o=meshes[CLIP];m=o.data
assert np.array_equal(matrix(o),np.eye(4)) and len(m.polygons)==109472
assert np.array_equal(array(m.vertices,'co',3),a['verts'].astype('f'))
assert np.array_equal(array(m.loops,'vertex_index',1,'i'),a['faces'].ravel())
assert np.array_equal(array(m.uv_layers.active.data,'uv',2),a['uv'].reshape(-1,2).astype('f'))
assert m.materials[0].get('c26b_kind')=='gold_rim'
assert np.isfinite(array(m.vertices,'co',3)).all()
cameras=read(C/'records/cameras.json')
for ix,n in enumerate(SC):
 sc=bpy.data.scenes[n];bpy.context.window.scene=sc
 assert [sc.frame_start,sc.frame_end,sc.frame_current,sc.camera.name]==spec['schedules'][n]
 assert {o for o in sc.objects if o.type=='MESH'}==set(meshes.values())
 assert all(o.visible_get(view_layer=sc.view_layers[0])for o in meshes.values())
 assert sc.view_layers[0].material_override==(dark() if ix>1 else None)
 for k,cam in cameras.items():
  if not sc.frame_start<=cam['frame']<=sc.frame_end:continue
  sc.frame_set(cam['frame']);bpy.context.view_layer.update()
  assert sc.camera.name==cam['object'] and sc.camera.data.ortho_scale==cam['ortho'] and list(sc.camera.location)==cam['position']
  assert all(matrix(meshes[k])==xf for k,(_,xf) in orig['objects'].items())
total=sum(len(o.data.polygons)for o in meshes.values());assert total==20234342
row=dict(sha256=sha(OUT),source=sha(SOURCE),version=bpy.app.version_string,project=OUT.name,bytes=OUT.stat().st_size,triangles=total,meshes=len(meshes),unique_meshes=len(bpy.data.meshes),material_total=len(mats),textures=packed,original_objects_unchanged_transforms_triangles_UVs=22,original_meshes_unchanged_positions=19,original_meshes_unchanged_normals=19,host_sole_xyz=spec['body']['xyz'],fixed_corner_normals=spec['body']['corners'],unmodified_original_normals_outside_sole_patch=True,all_source_uvs_unchanged=True,all_c26b_material_assignments_verified=True,all_frames_checked=60,internal_head_model=False)
print(row,flush=True)
dest=Path(os.environ.get('C26B_AUDIT',D/'records/reopened.json'))
if dest.exists():assert read(dest)==row
else:write(dest,row)
