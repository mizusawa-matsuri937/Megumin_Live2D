from pathlib import Path
import bpy,sys,numpy as np,json,os,hashlib
D=Path(__file__).resolve().parents[1]
B=D.parent
W=Path(os.environ['C25_TMP'])
sys.path.insert(0,str(D/'material'))
import fabric
import finish
for k,v in [('shawl',.070),('shirt',.075),('ribbon',.080)]:
 q=list(fabric.PALETTE[k]);q[3]=v;fabric.PALETTE[k]=tuple(q)
def read(p):return json.loads(p.read_text())
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def group(ob,label):
 if label not in bpy.data.collections:bpy.context.scene.collection.children.link(bpy.data.collections.new(label))
 c=bpy.data.collections[label]
 if ob.name not in c.objects:c.objects.link(ob)
 for old in list(ob.users_collection):
  if old!=c:old.objects.unlink(ob)
def mat(key):
 if key=='neck':
  if 'C25  |  颈部过渡' in bpy.data.materials:return bpy.data.materials['C25  |  颈部过渡']
  m=bpy.data.materials.new('C25  |  颈部过渡');m.use_nodes=True;m.diffuse_color=(*fabric.linear('F5C5AF'),1)
  bs=m.node_tree.nodes.get('Principled BSDF');bs.inputs['Base Color'].default_value=m.diffuse_color
  bs.inputs['Roughness'].default_value=.49
  bs.inputs['Specular IOR Level'].default_value=.36
  return m
 return finish.textile(fabric.make(key),key)
def build(key,vs,fs,z,labels,uv,collection):
 me=bpy.data.meshes.new(key)
 me.vertices.add(len(vs));me.vertices.foreach_set('co',np.ascontiguousarray(vs,dtype='f').ravel())
 me.loops.add(fs.size);me.loops.foreach_set('vertex_index',np.ascontiguousarray(fs,dtype='i').ravel())
 me.polygons.add(len(fs));me.polygons.foreach_set('loop_start',np.arange(len(fs),dtype='i')*3)
 me.polygons.foreach_set('use_smooth',np.ones(len(fs),bool))
 me.update(calc_edges=True)
 if uv is not None:
  layer=me.uv_layers.new(name='Fabric UV',do_init=False)
  layer.data.foreach_set('uv',np.ascontiguousarray(uv,dtype='f').ravel())
 for label in labels:me.materials.append(mat(label))
 assert z.min()>=0 and z.max()<len(labels)
 me.polygons.foreach_set('material_index',np.asarray(z,dtype='i').ravel())
 me.update()
 ob=bpy.data.objects.new(key,me);group(ob,collection)
 return ob
items={
 'stand':('领下系带',['tie','tie']),
 'seat':('扣背承托',['gold','gold_rim']),
 'collar':('双侧翻领',['collar','collar_inner']),
 'knot':('领带结',['tie','stripe']),
 'blade':('领带',['tie','stripe']),
 'mantle':('黄色披肩',['shawl','shawl_fold']),
 'binding':('绳边内贴边',['coat']),
 'cord':('莓红编绳',['braid','braid_alt']),
 'tailR':('右垂带',['ribbon','braid_alt']),
 'tailL':('左垂带',['ribbon','braid_alt']),
 'gold':('圆扣',['gold','gold_rim'])}
def path_for(k):return D/('braid' if k=='cord' else 'records')/(k+'.npz')
def pieces():
 for k,(label,ms) in items.items():
  data=np.load(path_for(k))
  for sub in (range(2) if k=='cord' else range(1)):
   v,f=data['verts'],data['faces'];uv=data['uv']
   if k=='cord':
    take=data['part']==sub;nums,ix=np.unique(f[take].ravel(),return_inverse=True)
    v=v[nums];f=ix.reshape(-1,3);uv=uv[take];z=data['part'][take]
   else:z=data['zone']
   col='07   领口与领带' if k in ('collar','stand','blade','knot') else '08   披肩与胸扣'
   ob=build('C25  |  '+label+(' '+str(sub+1) if k=='cord' else ''),v,f,z,ms,uv,col)
   ob['source_part']=k
   ob['source_sha256']=sha(path_for(k))
   ob['layer']=sub
   print('Loaded',k,sub,len(f),flush=True)
