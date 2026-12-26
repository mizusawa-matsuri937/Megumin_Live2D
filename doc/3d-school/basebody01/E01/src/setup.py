import bpy,numpy as np,sys,json
from pathlib import Path
E=Path(__file__).resolve().parents[1]
a=E.parents[1]/'assembly03'
bpy.ops.wm.open_mainfile(filepath=str(a/'model/Megumin_School_A03.blend'),load_ui=False,use_scripts=False)
s=bpy.context.scene;s.frame_set(1);sl=list(bpy.data.scenes)
def arr(col,what):
 v=np.empty(len(col),'f');col.foreach_get(what,v);return v
o=next(o for o in s.objects if '红魔校服与腿靴' in o.name)
c=np.load(E/'research/wrist/cuff.npz')
np.save(E/'work/dye.npy',arr(o.data.attributes['Dye blend'].data,'value').reshape(-1,3)[c['source_face'][c['I']==34]])
for m in bpy.data.materials:
 if '肌色' in m.name:
  print(m.name,[(n.type,n.name,n.label) for n in m.node_tree.nodes if n.type in ['ATTRIBUTE','TEX_IMAGE','NORMAL_MAP','TEX_COORD','UVMAP','BSDF_PRINCIPLED','BSDF_DIFFUSE','GROUP','NEW_GEOMETRY']])
print([(l.name,l.data.energy,list(l.location))for l in s.objects if l.type=='LIGHT'])
print('render',s.cycles.samples,s.cycles.use_denoising,s.cycles.max_bounces,s.render.film_transparent,s.world.name,[(k.name,k.view_layers[0].material_override)for k in sl],[(i.name,i.size[:])for i in bpy.data.images if i.packed_file])
print('normal',[(o.name,o.data.has_custom_normals)for o in s.objects if o.type=='MESH' and ('Hand.' in o.name or 'Glove.' in o.name)])
print('collection',[(c.name,len(c.objects))for c in bpy.data.collections])
print('world',s.world.name, [o.name for o in s.objects if o.type=='LIGHT'])
