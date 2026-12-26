import sys,os
sys.path.insert(0,os.path.dirname(__file__))
from common import *
s,b,h=load()
def info(o):
 m=o.data
 return dict(type=o.type,part=o.get('E01_key'),kind=o.get('E01_kind'),collections=[c.name for c in o.users_collection],parent=o.parent.name if o.parent else None,render=not o.hide_render,view=not o.hide_viewport,mesh=m.name if m else None,verts=len(m.vertices) if o.type=='MESH' else 0,mods=[[k.name,k.type] for k in o.modifiers],keys={k.name:k.value for k in m.shape_keys.key_blocks} if o.type=='MESH' and m.shape_keys else {},matrix=np.array(o.matrix_world).tolist(),det=o.matrix_world.to_3x3().determinant(),data_users=m.users if m else None,groups=list(o.vertex_groups.keys())if o.type=='MESH' else [])
o1={o.name:info(o)for o in s.objects}
D=dict(scene=s.name,objects=o1,collections={c.name:[c.hide_viewport,c.hide_render]for c in bpy.data.collections},markers=[(m.frame,m.name,m.camera.name if m.camera else None)for m in s.timeline_markers],views=list(s.view_layers.keys()),counts={k:sum(o.get('E01_kind')==k for o in s.objects)for k in ['marker','link','proxy']},armatures=len(bpy.data.armatures),gear={k:o.name for k,o in cloth(s).items()},attributes={a.name:[a.domain,a.data_type,len(a.data)]for a in b.data.attributes})
save(P/'records/input.json',D)
print('N01',D['counts'],D['armatures'],D['attributes'],flush=True)
m=b.data;v=coord(b);f=tri(m);base=read(N/'qa/reopened.json');assert sig(v)==base['hashes']['xyz'] and sig(f)==base['hashes']['triangles']
def subset(k,m,v,f,mask=None,keys=None,body=False):
 fi=np.flatnonzero(mask[f].any(1)).astype('i') if mask is not None else np.arange(len(f),dtype='i')
 ii=np.flatnonzero(np.bincount(f[fi].ravel(),minlength=len(v))).astype('i') if mask is not None else np.arange(len(v),dtype='i')
 ix=np.empty(len(v),'i');ix[ii]=np.arange(len(ii),dtype='i')
 polys=field(m.loop_triangles,'polygon_index',1,'i')[fi]
 d=dict(v=v[ii],f=ix[f[fi]],ids=ii,faces=fi,polys=polys,mat=field(m.polygons,'material_index',1,'i')[polys])
 if body:
  for n in ['E02 Region','Cage Face','E02 Source','E02 Guard','E02 Cover','E02 Kit']:
   a=m.attributes.get(n)
   if a:d[n]=field(a.data,'value',1,'i')[ii if a.domain=='POINT' else polys]
  if k in ['feet','shoulder','spine','legs','arms']:
   corners=field(m.loop_triangles,'loops',3,'i')[fi]
   for u in m.uv_layers:d[u.name]=field(u.uv,'vector',2)[corners]
 if keys:
  for n,a in keys.items():d[n]=a[ii]
 np.savez(W/(k+'.npz'),**d)
 print(k,len(ii),len(fi),flush=True)
y=np.abs(v[:,1]);z=v[:,2]
masks={'shoulder':z>.737,'spine':(z>.565)&(y<.117),'legs':(z<.755)&(y<.127)&(z>.134),'feet':z<.15,'arms':(y>.088)&(z>.557)}
for k,mask in masks.items():subset(k,m,v,f,mask,body=True)
design=next(q for q in bpy.data.meshes if q.name.startswith('K · 6544'))
np.savez(W/'design.npz',v=field(design.vertices),f=field(design.loops,'vertex_index',1,'i').reshape(-1,4),ids=np.arange(len(design.vertices)),faces=np.arange(len(design.polygons)))
keys={k.name:field(k.data) for k in m.shape_keys.key_blocks if k.name!='Basis'}
for side,sign in zip('LR',[1,-1]):subset('hand'+side,m,v,f,(v[:,1]*sign>.138)&(z<.632),keys,True)
del v,f,keys,y,z,m,masks
bpy.context.window.view_layer=s.view_layers[1]
bpy.context.view_layer.update()
g=bpy.context.evaluated_depsgraph_get()
for k,o in cloth(s).items():
 m=o.data; keys={a.name:transform(field(a.data),o.matrix_world) for a in m.shape_keys.key_blocks if a.name!='Basis'} if m.shape_keys else None
 subset(k,m,coord(o),tri(m),keys=keys)
 if o.modifiers:
  e=o.evaluated_get(g);subset(k+'_eval',e.data,coord(e),tri(e.data))
eh=h.evaluated_get(g);hv=coord(eh)
subset('head',eh.data,hv,tri(eh.data),hv[:,2]<1.004)
for mat in cloth(s)['shirt'].data.materials:
 if mat and mat.node_tree:print(mat.name,[(l.from_node.name,l.from_socket.name,l.to_node.name) for l in mat.node_tree.links if l.from_node.type=='NEW_GEOMETRY'])
print('DONE',flush=True)
