import sys,os;sys.dont_write_bytecode=True;sys.path.insert(0,os.path.dirname(__file__))
from common import *
import skin,build_rig,time
def collection(s,n,hide=False):
 c=bpy.data.collections.new(n)
 s.collection.children.link(c);c.hide_viewport=hide;c.hide_render=hide
 return c

def assign(o,kind,rig):
 now=time.monotonic()
 v=coord(o)
 assert not len(o.vertex_groups),o.name
 hist=np.zeros(len(v),'u1');sums=np.zeros(len(v),'d')
 records={}
 names={p.name for p in rig.data.bones if p.use_deform}
 for ids,w in skin.batches(v,kind):
  for k,a in w.items():
   assert k in names,k
   g=o.vertex_groups.get(k) or o.vertex_groups.new(name=k)
   add=g.add
   ix=(a>0)
   idx=ids[ix];amount=a[ix];hist[idx]+=1;sums[idx]+=amount
   full=amount==1
   if full.any():
    for chunk in np.array_split(idx[full],max(1,int(full.sum()//120000))):add(chunk.tolist(),1.,'REPLACE')
   # Avoid visible terracing on the fingertip mesh. No 8-bit weight quantisation.
   for pt,val in zip(idx[~full].tolist(),amount[~full].tolist()):add([pt],val,'REPLACE')
   if k not in records:records[k]=hashlib.sha256()
   records[k].update(idx.tobytes());records[k].update(amount.tobytes())
 err=np.abs(sums-1)
 assert hist.min()>0 and err.max()<1.e-6,(o.name,hist.min(),err.max())
 md=o.modifiers.new('E03 · 关节 / 保持体积','ARMATURE')
 md.object=rig;md.use_deform_preserve_volume=True;md.use_vertex_groups=True;md.use_bone_envelopes=False
 if kind=='body' and o.modifiers[0].type=='NODES':
  o.modifiers.move(len(o.modifiers)-1,0)
 r=dict(name=o.name,vertices=len(v),groups=len(records),influence_hist=np.bincount(hist),max_error=float(err.max()),mean_error=float(err.mean()),digest={k:h.hexdigest()for k,h in records.items()},seconds=round(time.monotonic()-now,3))
 o['E03_binder']=kind
 print('SKIN',kind,len(v),r['groups'],r['max_error'],r['seconds'],flush=True)
 return r

def transfer(body,gl,gr):
 for left,right,L,R in [(body,body,slice(118599,1994482),slice(2002587,3878470)),(gl,gr,slice(None),slice(None))]:
  assert left.matrix_world.is_identity and right.matrix_world.is_identity
  vl=field(left.data.vertices);v=field(right.data.vertices)
  if not right.data.shape_keys:right.shape_key_add(name='Basis',from_mix=False)
  k=right.shape_key_add(name='E03 · rod.R',from_mix=False)
  q=field(left.data.shape_keys.key_blocks['rod'].data)
  v[R]=skin.hands.transfer_key(vl[L],q[L],v[R])
  k.data.foreach_set('co',v.ravel());k.value=0;right.data.update()
  print('KEY',right.name,sig(v),flush=True)

def fitting(s,wear,reference):
 for tag in ['shirt','shorts']:
  src=wear[tag]
  e=src.evaluated_get(bpy.context.evaluated_depsgraph_get())
  mesh=bpy.data.meshes.new_from_object(e,preserve_all_data_layers=True,depsgraph=bpy.context.evaluated_depsgraph_get())
  o=bpy.data.objects.new('E03 | '+src.name.split('| ')[-1],mesh)
  mesh.name='E03 · '+tag+' · N01 衣层'
  o.matrix_world=src.matrix_world.copy()
  oc=src.users_collection[0];oc.objects.link(o);reference.objects.link(src);oc.objects.unlink(src)
  src.hide_render=True;src.hide_viewport=True
  v=coord(o);vv=np.load(W/(tag+'_eval.npz'))['v']
  assert sig(v)==sig(vv),(tag,len(v),len(vv))
  if tag=='shirt':
   a=mesh.attributes.new('E03 Rest BU','FLOAT_VECTOR','POINT')
   a.data.foreach_set('vector',v.ravel())
   for i,mat in enumerate(mesh.materials):
    if mat and 'Warm white' in mat.name:
     mat=mat.copy();mesh.materials[i]=mat;mat.name='E03 | Warm white · 插肩色带固定'
     tree=mat.node_tree
     link=next(l for l in tree.links if l.from_node.type=='NEW_GEOMETRY' and l.from_socket.name=='Position' and l.to_node.type=='SEPXYZ')
     node=tree.nodes.new('ShaderNodeAttribute');node.attribute_name=a.name;node.location=link.from_node.location+__import__('mathutils').Vector((0,-340))
     tree.links.new(node.outputs['Vector'],link.to_socket)
  wear[tag]=o
 return wear

def build():
 s,b,h=load()
 assert not bpy.data.armatures and len(s.timeline_markers)==26
 s.name='E03 · 惠惠 · 关节试弯'
 bpy.context.preferences.filepaths.save_version=0
 for m in list(s.timeline_markers):s.timeline_markers.remove(m)
 s.camera=next(o for o in s.objects if o.get('E02')=='front')
 s.frame_set(1);bpy.context.window.view_layer=s.view_layers[1]
 bpy.context.view_layer.update()
 rig=build_rig.create(collection(s,'00 · E03 临时骨架'))
 build_rig.attach_proxies(rig)
 ref=collection(s,'71 · N01 衣片源与 6544 设计参考',True)
 wear=fitting(s,cloth(s),ref)
 cage=next(m for m in bpy.data.meshes if m.name.startswith('K · 6544'))
 wire=bpy.data.objects.new('E03 | 旧设计笼 · 仅比较',cage);ref.objects.link(wire)
 wire.display_type='WIRE';wire.hide_render=True
 transfer(b,wear['gloveL'],wear['gloveR'])
 stats={}
 for k,o in [('body',b),('head',h),*wear.items()]:
  stats[k]=assign(o,k,rig);gc.collect()
 save(P/'records/skin.json',stats)
 bpy.context.window.view_layer=s.view_layers[0]
 bpy.context.view_layer.update()
 s['E03_input']=N01
 s['E03_role']='全身临时 FK · 离散关节验证，使用 1 至 20 帧，无旧相机标记。'
 s['E03_floor']=[.018,0.]
 s.render.filepath='//../work/E03_'
 return s,b,h,rig,wear

if __name__=='__main__':
 s,b,h,rig,wear=build()
 path=W/'binding.blend'
 bpy.ops.wm.save_as_mainfile(filepath=str(path),compress=True)
 print('BIND',path.stat().st_size,flush=True)
