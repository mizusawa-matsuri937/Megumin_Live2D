"""Direct frozen-data comparison. Run in Blender on C25B then C25C, nothing is saved to either scene."""
import bpy,sys,os,numpy as np,hashlib,json
from pathlib import Path
D=Path(__file__).resolve().parents[1]
W=Path(os.environ['C25C_TMP'])
s=bpy.context.scene
def digest(b):return hashlib.sha256(b).hexdigest()
def arr(data,n,key,dtype='f'):
 a=np.empty(len(data)*n,dtype);data.foreach_get(key,a);return digest(a)
def val(v):
 try:return list(v)
 except TypeError:return v
def nodegraph(t):
 nodes={}
 for x in t.nodes:
  nodes[x.name]=dict(type=x.bl_idname,attributes={k:getattr(x,k) for k in ('operation','blend_type','attribute_name','space','interpolation','uv_map','distribution','extension','projection','is_active_output') if hasattr(x,k)},image=x.image.name if getattr(x,'image',None) else None,inputs={p.identifier:val(p.default_value) for p in x.inputs if hasattr(p,'default_value')})
 links=sorted((z.from_node.name,z.from_socket.identifier,z.to_node.name,z.to_socket.identifier) for z in t.links)
 return digest(json.dumps([nodes,links],sort_keys=True,default=str).encode())
def matrix(ob):
 return [list(r) for r in ob.matrix_world]
host,=[x for x in s.objects if x.type=='MESH' and len(x.data.polygons)>3000000 and not x.name.startswith('Hand.')]
targets=[o for o in s.objects if o.type=='MESH' and o!=host]
assert len(targets)==21
def part(m):
 r=dict(pos=arr(m.vertices,3,'co'),triangles=arr(m.loops,1,'vertex_index','i'),mat=arr(m.polygons,1,'material_index','i'),smooth=arr(m.polygons,1,'use_smooth',bool),custom=m.has_custom_normals,vertex_count=len(m.vertices),tri_count=len(m.polygons),slots=[x.name for x in m.materials])
 if m.uv_layers.active:r['uv']=arr(m.uv_layers.active.data,2,'uv')
 if 'ClothTone' in m.attributes:r['tone']=arr(m.attributes['ClothTone'].data,1,'value')
 return r
frozen=dict(matrices={o.name:matrix(o) for o in targets},parts={m.name:part(m) for m in set(o.data for o in targets)},host=matrix(host),
 materials={x.name:nodegraph(x.node_tree) for x in [m for ob in targets for m in ob.data.materials]},packed={im.name:digest(im.packed_file.data) for im in bpy.data.images if im.packed_file},lights={o.name:[matrix(o),o.data.energy,o.data.size,list(o.data.color)] for o in s.objects if o.type=='LIGHT'},world=nodegraph(s.world.node_tree),view=[s.view_settings.view_transform,s.view_settings.look,s.view_settings.gamma,s.view_settings.exposure])
assert len(frozen['lights'])==4 and len(frozen['packed'])==6
mainfile=Path(bpy.data.filepath)
ref=mainfile.name=='Megumin_School_C25B.blend'
assert ref or mainfile.name=='Megumin_School_C25C.blend'
prev=D.parent/'stageC2-5b'
with mainfile.open('rb') as f:fp=hashlib.file_digest(f,'sha256').hexdigest()
if ref:assert fp==json.loads((prev/'records/reopened.json').read_text())['sha256']
d=np.load(D/'records/change.npz')
ids=d['ids']
hostmesh=host.data
frozen['geometry']=part(hostmesh)
del frozen['geometry']['mat']
frozen['cameras']={o.name:[matrix(o),o.data.type,o.data.ortho_scale] for o in s.objects if o.type=='CAMERA'}
frozen['body_materials']={m.name:nodegraph(m.node_tree) for m in hostmesh.materials}
frozen['groups']={n.name:nodegraph(n) for n in bpy.data.node_groups if n.bl_idname=='ShaderNodeTree'}
assert sum(len(o.data.polygons)for o in s.objects if o.type=='MESH')==20124870
assert len(hostmesh.polygons)==5199434 and np.all(np.diff(ids)>0)
for name,seq,key,n,dt,orig,now in [('slot',hostmesh.polygons,'material_index',1,'i','prior','mat'),('zone',hostmesh.attributes['Uniform region'].data,'value',1,'i',None,'zone'),('weight',hostmesh.attributes['Dye blend'].data,'value',3,'f','old_w','mix')]:
 a=np.empty(len(seq),dt);seq.foreach_get(key,a);a=a.reshape(-1,n)
 old=d[orig] if orig else np.ones(len(ids),'i')
 target=old if ref else d[now]
 assert np.array_equal(a[ids],target.reshape(-1,n)),name
 a[ids]=old.reshape(-1,n)
 frozen['restored_'+name]=digest(a)
r=json.dumps(frozen,sort_keys=True,ensure_ascii=False,indent=2)
if ref:(W/'original.json').write_text(r)
else:
 original=(W/'original.json').read_text()
 assert original==r,[n for n in frozen if json.loads(r)[n]!=json.loads(original)[n]]
 (D/'records/unchanged.json').write_text(r)
 v=dict(sha256=fp,base=json.loads((prev/'records/reopened.json').read_text())['sha256'],file=mainfile.name,bytes=mainfile.stat().st_size,version=bpy.app.version_string,scene=s.name,triangles=20124870,mesh_objects=22,clothing_faces=len(hostmesh.polygons),changed_candidates=len(ids),outer_faces=int((d['mat']==0).sum()),blended_faces=int((d['mat']==23).sum()),cameras=len(frozen['cameras']),lights=4,packed_maps=6,unchanged=digest(r.encode()),unlisted_changes=0)
 (D/'records/reopened.json').write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n')
 print(v)
print('Mesh hashes',mainfile.name,digest(r.encode()))
