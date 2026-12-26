"""Read only E01, export the exact K support and hand data in the working directory."""
import sys,json,numpy as np,bpy,hashlib
from pathlib import Path
E=Path(__file__).resolve().parents[1];O=E.parent/'E01'
src=O/'model/Megumin_BaseBody_E01.blend'
with src.open('rb')as h:d=hashlib.file_digest(h,'sha256').hexdigest()
assert d=='439d6586ed64239334195e0c232a51d75ea0ac28bb72154ccde76fc60e227a82'
bpy.ops.wm.open_mainfile(filepath=str(src),load_ui=False,use_scripts=False)
s=bpy.context.scene
def get(x):return next(o for o in s.objects if o.name.startswith(x))
def read(cl,k,n=1,d='i'):
 a=np.empty(n*len(cl),d);cl.foreach_get(k,a);return a.reshape(-1,n) if n>1 else a
body=get('E01.K | Body')
raw=body.data
base_q=read(raw.loops,'vertex_index').reshape(-1,4);base_v=read(raw.vertices,'co',3,'f')
raw.attributes.new('E02source','INT','FACE').data.foreach_set('value',np.arange(len(base_q),dtype='i'))
raw.update();bpy.context.view_layer.update()
m=body.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
v=read(m.vertices,'co',3,'f');f=read(m.loop_triangles,'vertices',3);q=read(m.loops,'vertex_index').reshape(-1,4)
pi=read(m.loop_triangles,'polygon_index');region=read(m.attributes['E01 Region'].data,'value')[pi];parent=read(m.attributes['E02source'].data,'value')[pi]
old=np.load(O/'work/support_K.npz');assert np.array_equal(v,old['body_v'])and np.array_equal(f,old['body_f'])
np.savez(E/'work/cage.npz',v=v,f=f,q=q,base_v=base_v,base_q=base_q,parent=parent,region=region,pi=pi)
print('CAGE',v.shape,f.shape,q.shape,region.min(),region.max(),np.unique(parent).size,flush=True)
report=dict(source=d,objects={},materials=[m.name for m in bpy.data.materials],images=[i.name for i in bpy.data.images if i.packed_file])
for x in ['Hand.L','Hand.R','Glove.L','Glove.R','A03 | 颈','E01.K | Body','04   D02']:
 ob=get(x);m=ob.data
 report['objects'][x]=dict(label=ob.name,matrix=np.array(ob.matrix_world).tolist(),vertices=len(m.vertices),triangles=len(m.loop_triangles),uv=[l.name for l in m.uv_layers],attrs=[[a.name,a.domain,a.data_type]for a in m.attributes],mats=[a.name for a in m.materials],custom=m.has_custom_normals)
 if x.startswith('Hand.'):
  uv=read(m.uv_layers[0].uv,'vector',2,'f').reshape(-1,3,2)
  v=read(m.vertices,'co',3,'f');f=read(m.loops,'vertex_index').reshape(-1,3)
  np.savez(E/('work/'+x+'.npz'),v=v,f=f,uv=uv,tint=read(m.attributes['Fingertip detail'].data,'value',1,'f'))
  print(x,np.min(uv),np.max(uv),flush=True)
print('SCENE',s.name,s.camera.name,flush=True)
(E/'records/source.json').write_text(json.dumps(report,ensure_ascii=False,indent=1))
