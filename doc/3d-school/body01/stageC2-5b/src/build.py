from pathlib import Path
import os,sys,bpy,numpy as np,json,hashlib
from mathutils import Vector
D=Path(__file__).resolve().parents[1]
W=Path(os.environ['C25B_TMP'])
sys.path.insert(0,str(D/'materials'))
import palette,selected
def read(p):return json.loads(p.read_text())
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def mesh(name,v,f,uv,materials,zone):
 m=bpy.data.meshes.new(name)
 m.vertices.add(len(v));m.vertices.foreach_set('co',np.ascontiguousarray(v,dtype='f').ravel())
 m.loops.add(f.size);m.loops.foreach_set('vertex_index',np.ascontiguousarray(f,dtype='i').ravel())
 m.polygons.add(len(f));m.polygons.foreach_set('loop_start',np.arange(len(f),dtype='i')*3)
 m.polygons.foreach_set('use_smooth',np.ones(len(f),bool));m.update(calc_edges=True)
 if uv is not None:
  layer=m.uv_layers.new(name='UVMap',do_init=False);layer.data.foreach_set('uv',np.ascontiguousarray(uv,dtype='f').ravel())
 for material in materials:m.materials.append(material)
 assert zone.min()>=0 and zone.max()<len(materials)
 m.polygons.foreach_set('material_index',np.ascontiguousarray(zone,dtype='i').ravel());m.update()
 return m
def attach(m,collection):
 if collection not in bpy.data.collections:bpy.context.scene.collection.children.link(bpy.data.collections.new(collection))
 ob=bpy.data.objects.new(m.name,m);bpy.data.collections[collection].objects.link(ob)
 return ob
def hardware():
 for k,(label,keys) in read(D/'belt/parts.json').items():
  p=D/'belt'/(k+'.npz')
  q=np.load(p)
  ob=attach(mesh('C25B  |  '+label,q['verts'],q['faces'],q['uv'],[selected.make(n) for n in keys],q['zone']),'10   腰带与金属件')
  ob['belt_part']=k;ob['source_sha256']=sha(p)
  print(k,len(ob.data.polygons),flush=True)

