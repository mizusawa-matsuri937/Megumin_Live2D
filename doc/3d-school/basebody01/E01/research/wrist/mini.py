import sys
sys.dont_write_bytecode=True
from pathlib import Path
import bpy, numpy as np
bpy.ops.wm.read_factory_settings(use_empty=True)
m=bpy.data.meshes.new('normals')
m.from_pydata([(0,0,0),(1,0,0),(1,1,0),(0,1,0),(2,0,0),(2,1,0)],[],[(0,1,2,3),(1,4,5,2)])
m.update()
for f in m.polygons:f.use_smooth=True
o=bpy.data.objects.new('example',m); bpy.context.scene.collection.objects.link(o)
ref=o.copy();ref.data=m.copy();bpy.context.scene.collection.objects.link(ref)
print('normals',m.has_custom_normals,m.normals_split_custom_set_from_vertices.__doc__)
v=np.zeros((6,3),'f4');v[0,1]=.5;v[0,2]=.8660254
for key,seq in [('2d',v),('1d',v.ravel()),('list',v.tolist())]:
 try:
  m.normals_split_custom_set_from_vertices(seq);print('worked',key)
 except Exception as e:print('error',key,str(e))
m.update()
print('attrs',[(a.name,a.domain,a.data_type) for a in m.attributes])
for q in [o,ref]:
 q.shape_key_add(name='basis')
 bend=q.shape_key_add(name='test')
 bend.data[4].co.z=1
 bend.data[5].co.z=1
 bend.value=1
bpy.context.view_layer.update()
for q in [o,ref]:
 evaluated=q.evaluated_get(bpy.context.evaluated_depsgraph_get())
 print(q.name,'automatic and deformed',np.array([v.vector for v in evaluated.data.corner_normals]))
