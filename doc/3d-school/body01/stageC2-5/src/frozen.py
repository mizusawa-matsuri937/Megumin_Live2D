"""Direct frozen-data comparison. Run in Blender on C24 then C25, nothing is saved to either scene."""
import bpy,sys,os,numpy as np,hashlib,json
from pathlib import Path
D=Path(__file__).resolve().parents[1]
W=Path(os.environ['C25_TMP'])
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
targets=[o for o in s.objects if o.name.startswith(('Glove.','Hand.'))]
assert len(targets)==4
def part(m):
 r=dict(pos=arr(m.vertices,3,'co'),triangles=arr(m.loops,1,'vertex_index','i'),mat=arr(m.polygons,1,'material_index','i'),smooth=arr(m.polygons,1,'use_smooth',bool),custom=m.has_custom_normals,vertex_count=len(m.vertices),tri_count=len(m.polygons),slots=[x.name for x in m.materials])
 if m.uv_layers.active:r['uv']=arr(m.uv_layers.active.data,2,'uv')
 if 'ClothTone' in m.attributes:r['tone']=arr(m.attributes['ClothTone'].data,1,'value')
 return r
frozen=dict(matrices={o.name:matrix(o) for o in targets},parts={m.name:part(m) for m in set(o.data for o in targets)},host=matrix(host),
 materials={x.name:nodegraph(x.node_tree) for x in list(host.data.materials)[:2]+[m for ob in targets for m in ob.data.materials]},packed={im.name:digest(im.packed_file.data) for im in bpy.data.images if im.packed_file},lights={o.name:[matrix(o),o.data.energy,o.data.size,list(o.data.color)] for o in s.objects if o.type=='LIGHT'},world=nodegraph(s.world.node_tree),view=[s.view_settings.view_transform,s.view_settings.look,s.view_settings.gamma,s.view_settings.exposure])
assert len(frozen['lights'])==4 and len(frozen['packed'])==6
text=json.dumps(frozen,sort_keys=True,indent=2,ensure_ascii=False)
if len(host.data.polygons)==4863900:
 assert Path(bpy.data.filepath).name=='Megumin_School_C24_H02S.blend'
 (W/'source.json').write_text(text)
else:
 assert len(host.data.polygons)==5173784
 before=(W/'source.json').read_text()
 assert before==text,[k for k in frozen if json.loads(text)[k]!=json.loads(before)[k]]
 (D/'records/frozen_equal.json').write_text(text)
print('Read',Path(bpy.data.filepath).name,'frozen data SHA',digest(text.encode()))
