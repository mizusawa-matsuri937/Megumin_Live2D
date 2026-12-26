"""Read-only inputs for cuff, skin and boot contact refinements."""
from pathlib import Path
import bpy,json,os,hashlib,numpy as np
D=Path(__file__).resolve().parents[1]
W=Path(os.environ['C26B_TMP'])
src=D.parent/'stageC2-6'
with Path(bpy.data.filepath).open('rb') as f:assert hashlib.file_digest(f,'sha256').hexdigest()==json.loads((src/'records/reopened.json').read_text())['sha256']
o=bpy.data.objects['C25B  |  红魔校服与腿靴'];m=o.data
def a(k,seq,name,dt,n):
 x=np.empty(len(seq)*n,dt);seq.foreach_get(name,x)
 np.save(W/(k+'.npy'),x.reshape(-1,n) if n>1 else x)
np.save(W/'offset.npy',np.array(o.location,'f'))
a('co',m.vertices,'co','f',3);a('faces',m.loops,'vertex_index','i',1)
a('mat',m.polygons,'material_index','i',1);a('zone',m.attributes['Uniform region'].data,'value','i',1)
a('mix',m.attributes['Dye blend'].data,'value','f',1)
for key in ['mix','faces']:
 x=np.load(W/(key+'.npy'));np.save(W/(key+'.npy'),x.reshape(-1,3))
(W/'slots.json').write_text(json.dumps([q.name for q in m.materials],ensure_ascii=False,indent=2))
(W/'materials.json').write_text(json.dumps({o.name:[[q.name,q.get('c25b_kind'),q.get('c25_kind'),list(q.diffuse_color),[n.node_tree.name for n in q.node_tree.nodes if n.type=='GROUP']] for q in o.data.materials] for o in bpy.context.scene.objects if o.type=='MESH'},ensure_ascii=False,indent=1))
print('ok',len(m.polygons),len(m.vertices),list(o.location),flush=True)
print('mat slot for hands',[(o.name,len(o.data.materials),list(q.name for q in o.data.materials)) for o in bpy.context.scene.objects if o.name.startswith(('Hand.','Glove.'))])

