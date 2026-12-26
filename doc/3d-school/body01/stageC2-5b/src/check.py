"""Inspect actual saved camera parameters, UVs, all new accessories and material groups."""
from pathlib import Path
import bpy,hashlib,json,os,numpy as np,sys
sys.dont_write_bytecode=True
D=Path(__file__).resolve().parents[1]
def read(f):return json.loads((D/f).read_text())
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def get(seq,key,shape,dt):
 a=np.empty(shape,dt);seq.foreach_get(key,a.ravel());return a
assembly=read('records/assembly.json')
p=Path(bpy.data.filepath);s=bpy.context.scene
assert p.samefile(D/'model/Megumin_School_C25B.blend')
assert len(bpy.data.scenes)==1 and s.name==assembly['scene'] and s.camera.name=='C25B  |  belt'
objects={o.name:len(o.data.polygons) for o in s.objects if o.type=='MESH'}
assert objects==assembly['objects'] and sum(objects.values())==20124870
assert all(not o.hide_render and not o.modifiers for o in s.objects if o.type=='MESH')
assert s.render.engine=='CYCLES' and s.view_settings.view_transform=='Standard'
assert len([o for o in s.objects if o.type=='LIGHT'])==4
packed={im.name:list(im.size) for im in bpy.data.images if im.packed_file}
assert packed==assembly['maps'] and len(packed)==6
cams=read('records/cameras.json')
for k,r in cams.items():
 o=bpy.data.objects['C25B  |  '+k]
 assert o.data.type=='ORTHO' and abs(o.data.ortho_scale-r['ortho'])<1.e-7
 assert abs(np.asarray(o.location)-r['pos']).max()<1.e-7 and list(o['pixels'])==r['px']
 assert np.dot((np.array(o.location)-r['target'])/2.70,np.asarray(o.matrix_world)[:3,2])>.99999
host=next(o for o in s.objects if o.name.startswith('C25B  |  红魔校服'))
m=host.data
slotnames=[mat.name for mat in m.materials]
assert m.has_custom_normals and slotnames==assembly['slots']
z=get(m.attributes['Uniform region'].data,'value',(len(m.polygons),),'i')
a=read('records/carrier.json');expected=a['zones']
assert np.array_equal(np.bincount(z,minlength=len(expected)),list(expected.values()))
assert [m.get('c25b_kind') for m in list(host.data.materials)[:len(expected)]]==list(expected)
transition=np.load(D/'records/mix.npz')
mix=get(m.attributes['Dye blend'].data,'value',(len(m.polygons),3),'f')
ids=transition['ids']
assert np.array_equal(mix[ids],transition['weights']) and np.isfinite(mix).all()
actual=get(m.polygons,'material_index',(len(m.polygons),),'i')
assert np.array_equal(actual,transition['assigned'])
for i in range(len(expected),len(m.materials)):
 t=m.materials[i].node_tree
 assert len([n for n in t.nodes if n.type=='GROUP'])==2
 assert next(n for n in t.nodes if n.type=='OUTPUT_MATERIAL').inputs[0].is_linked
# Per-corner and spatial equality, without reliance on render-time hashes.
items={}
for o in s.objects:
 k=o.get('belt_part')
 if k:src=D/'belt'/(k+'.npz')
 elif o.name=='C25B  |  内层搭接折片':src=D/'legs/pleat.npz';k='pleat'
 else:continue
 assert o['source_sha256']==sha(src)
 mesh=o.data;d=np.load(src)
 assert np.array_equal(np.eye(4),np.array(o.matrix_world))
 for seq,attr,n,kind in [(mesh.vertices,'co','verts','f'),(mesh.loops,'vertex_index','faces','i'),(mesh.uv_layers.active.data,'uv','uv','f'),(mesh.polygons,'material_index','zone','i')]:
  assert np.array_equal(get(seq,attr,d[n].shape,kind),d[n]),(n,k)
 items[k]=dict(triangles=len(mesh.polygons),sha256=o['source_sha256'],materials=[mat.get('c25b_kind') for mat in mesh.materials])
assert len(items)==5
for k in ('strap','tab','frame','pin'):assert items[k]['materials']==read('belt/parts.json')[k][1]
report=dict(blender=bpy.app.version_string,project=p.name,sha256=sha(p),bytes=p.stat().st_size,scene=s.name,instances=sum(objects.values()),mesh_count=len(objects),cameras=len(cams),lights=4,packed=packed,accessories=items,new_parts_uv_and_arrays_identical=True,transition_faces=len(ids),transition_groups=len(transition['pairs']),carrier_normals=m.has_custom_normals)
print('Verified',report['sha256'],len(objects),report['instances'],len(items),'new components')
(D/'records/reopened.json').write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n')

