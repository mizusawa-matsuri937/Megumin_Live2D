from pathlib import Path
import numpy as np,bpy
E=Path(__file__).resolve().parents[1]
with bpy.data.libraries.load(str(E.parents[1]/'assembly03/model/Megumin_School_A03.blend'),link=False) as (a,b):
 b.objects=[x for x in a.objects if 'Editable head' in x]
m=b.objects[0].data
a=np.zeros(len(m.loop_triangles)*3,'i');m.loop_triangles.foreach_get('vertices',a)
f=a.reshape(-1,3)[np.load(E.parents[1]/'assembly02/research/locks/mask.npz')['fi']]
co=np.zeros(len(m.vertices)*3,'f');m.vertices.foreach_get('co',co)
np.savez(E/'work/head_hair.npz',f=f,co=co.reshape(-1,3)[np.unique(f)])
