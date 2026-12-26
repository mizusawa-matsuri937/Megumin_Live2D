import bpy,numpy as np,json,hashlib
from pathlib import Path
E=Path(__file__).resolve().parents[1]
A=E.parents[1]/'assembly03'
src=A/'model/Megumin_School_A03.blend'
with src.open('rb') as f: assert hashlib.file_digest(f,'sha256').hexdigest()=='847f9dca1d778e996bd9830e0846cf29b3a6fc3172f58bc143e1e6dca854c439'
bpy.ops.wm.open_mainfile(filepath=str(src),load_ui=False,use_scripts=False)
s=bpy.context.scene;s.frame_set(1)
def arr(col,what,n=1,d='f'):
 a=np.empty(len(col)*n,dtype=d);col.foreach_get(what,a);return a.reshape(-1,n) if n>1 else a
def mesh(ob):
 m=ob.data;return arr(m.vertices,'co',3),arr(m.loop_triangles,'vertices',3,'i')
obs=[o for o in s.objects if o.type=='MESH']
def get(t):return next(o for o in obs if t in o.name)
def info(o):
 m=o.data
 return dict(name=o.name,v=len(m.vertices),f=len(m.polygons),mat=[x.name for x in m.materials],uv=[x.name for x in m.uv_layers],attributes=[[x.name,x.domain,x.data_type] for x in m.attributes],matrix=np.array(o.matrix_world).tolist(),custom=m.has_custom_normals,parent=o.parent and o.parent.name)
d=[info(o) for o in obs];print(s.name,len(d),s.view_settings.view_transform,flush=True)
(E/'records/objects.json').write_text(json.dumps(d,indent=2,ensure_ascii=False))
H,HF=mesh(get('Hand.L'));G,GF=mesh(get('Glove.L'))
np.savez(E/'work/hand.npz',H=H,HF=HF,G=G,GF=GF,**{k:np.array(get(t).matrix_world) for k,t in zip(('L','R','LG','RG'),('Hand.L','Hand.R','Glove.L','Glove.R'))})
print('hand',H.shape,G.shape,flush=True)
o=get('红魔校服与腿靴');V,F=mesh(o);M=np.array(o.matrix_world)
V=V@M[:3,:3].T+M[:3,3]
np.savez(E/'work/shell.npz',V=V,F=F,I=arr(o.data.polygons,'material_index',1,'i'),mats=[x.name for x in o.data.materials])
print('shell',V.shape,F.shape,flush=True)
for o in obs:
 if 'D02' in o.name or 'Hand.' in o.name or 'Glove.' in o.name or '红魔校服与腿靴' in o.name:print(info(o))
