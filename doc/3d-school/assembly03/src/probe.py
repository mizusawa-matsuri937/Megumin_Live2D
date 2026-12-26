import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from common import *
def take(p,key,width=1,dtype='f4'):
 arr=np.empty((len(p),width),dtype);p.foreach_get(key,arr.ravel());return arr if width>1 else arr[:,0]
def mesh(o,name,threshold):
 m=o.data;M=np.array(o.matrix_world)
 v=(take(m.vertices,'co',3)@M[:3,:3].T+M[:3,3]).astype('f4')
 assert len(m.loops)==3*len(m.polygons)
 idx=take(m.loops,'vertex_index',1,'i4').reshape(-1,3)
 fi=np.where(v[:,2][idx].max(1)>threshold)[0]
 ids,reindex=np.unique(idx[fi].ravel(),return_inverse=True)
 f=reindex.reshape(-1,3).astype('i4')
 out=dict(v=v[ids],ids=ids,fi=fi,f=f,n=take(m.vertices,'normal',3)[ids],cn=take(m.corner_normals,'vector',3).reshape(-1,3,3)[fi],mat=take(m.polygons,'material_index',1,'i4')[fi],names=np.array([sl.name for sl in o.material_slots]),M=M)
 for at in m.attributes:
  if at.domain=='POINT' and at.data_type=='FLOAT':out[at.name]=take(at.data,'value')[ids]
 np.savez(W/(name+'.npz'),**out)
 print(name,len(ids),len(fi),list(out),flush=True)
def value(v):
 try:return list(v)
 except:return v
def tree(t):
 out={}
 for n in t.nodes:
  d={'kind':n.type}
  for a in ('operation','blend_type','attribute_name','interpolation_type','space','label','use_clamp','clamp','data_type','vector_type'):
   if hasattr(n,a): d[a]=getattr(n,a)
  if hasattr(n,'node_tree') and n.node_tree:d['group']=n.node_tree.name
  if hasattr(n,'color_ramp'):d['ramp']=[(e.position,list(e.color))for e in n.color_ramp.elements]
  d['inputs']={str(i)+' '+p.name:('FROM '+p.links[0].from_node.name+'.'+p.links[0].from_socket.name if p.is_linked else value(p.default_value)) for i,p in enumerate(n.inputs) if p.is_linked or hasattr(p,'default_value') and p.enabled}
  out[n.name]=d
 return out
s=source()
result={t.name:tree(t) for t in bpy.data.node_groups if t.bl_idname=='ShaderNodeTree'}
result.update({m.name:tree(m.node_tree) for m in bpy.data.materials if m.node_tree})
dump('trees.json',result)
for name,contains,z in [('collar','双侧翻领',-1),('body','红魔校服与腿靴',.76),('shawl','黄色披肩',-1)]:
 ob=next(x for x in s.objects if x.type=='MESH' and contains in x.name);mesh(ob,name,z)

