"""Geometry-only GLB for Tripo. Isolated export triangles and no scene identifiers."""
import sys,os,struct,time
sys.path.insert(0,os.path.dirname(__file__));sys.dont_write_bytecode=True
from common import *
s,b,h=load();bpy.context.window.view_layer=s.view_layers[0];s.frame_set(1)
assert len(b.data.vertices)==3886575 and sig(field(b.data.vertices))==read(N/'qa/reopened.json')['hashes']['xyz']
guide=cloth(s)
out=[];stats=[]
for tag,o,ratio in [('tee',guide['shirt'],1),('shorts',guide['shorts'],1),('head',h,.075),('body',b,.18)]:
 timer=time.monotonic()
 src=o.evaluated_get(bpy.context.evaluated_depsgraph_get())
 count=len(src.data.loop_triangles)
 if ratio<1:
  # Native progressive reduction used only to meet the service's transfer ceiling.
  # The .blend is read-only. Dispose of non-geometry layers on the in-memory transfer mesh.
  v=coord(src);f=tri(src.data)
  m=bpy.data.meshes.new('transfer')
  m.vertices.add(len(v));m.vertices.foreach_set('co',v.ravel())
  m.loops.add(f.size);m.loops.foreach_set('vertex_index',f.ravel())
  m.polygons.add(len(f));m.polygons.foreach_set('loop_start',np.arange(0,f.size,3,dtype='i'))
  m.update(calc_edges=True);del v,f
  tmp=bpy.data.objects.new('work',m);s.collection.objects.link(tmp)
  md=tmp.modifiers.new('transfer budget','DECIMATE');md.decimate_type='COLLAPSE';md.ratio=ratio;md.use_collapse_triangulate=True
  print('pack',tag,count,flush=True)
  bpy.context.view_layer.update()
  src=tmp.evaluated_get(bpy.context.evaluated_depsgraph_get())
 v=coord(src);f=tri(src.data)
 # glTF world +Y up, +Z forward, +X to the viewer's right.
 v=np.ascontiguousarray(v[:,[1,2,0]],dtype='<f4')
 out.append((v,f));stats.append(dict(part=tag,input=count,out=len(f),vertices=len(v),xyz=sig(v),tri=sig(f)))
 print(tag,v.shape,f.shape,round(time.monotonic()-timer,2),flush=True)
 if ratio<1:
  bpy.data.objects.remove(tmp,do_unlink=True);bpy.data.meshes.remove(m);gc.collect()
off=0;faces=[]
for v,f in out:faces.append(f+off);off+=len(v)
v=np.vstack([q[0]for q in out]);f=np.vstack(faces).astype('<u4')
assert f.max()<len(v) and np.isfinite(v).all()
size=v.nbytes+f.nbytes
d=dict(asset=dict(version='2.0'),scene=0,scenes=[dict(nodes=[0])],nodes=[dict(mesh=0)],meshes=[dict(primitives=[dict(attributes={'POSITION':0},indices=1,mode=4)])],buffers=[dict(byteLength=size)],bufferViews=[dict(buffer=0,byteOffset=0,byteLength=v.nbytes,target=34962),dict(buffer=0,byteOffset=v.nbytes,byteLength=f.nbytes,target=34963)],accessors=[dict(bufferView=0,componentType=5126,count=len(v),type='VEC3',min=v.min(0).tolist(),max=v.max(0).tolist()),dict(bufferView=1,componentType=5125,count=f.size,type='SCALAR')])
data=json.dumps(d,separators=(',',':')).encode();data+=b' '*(-len(data)%4)
file=P/'tripo'/'N01_fit.glb'
with open(file,'wb')as fh:
 fh.write(struct.pack('<4sIIII',b'glTF',2,28+len(data)+size,len(data),0x4E4F534A));fh.write(data);fh.write(struct.pack('<I4s',size,b'BIN\x00'));fh.write(v.tobytes());fh.write(f.tobytes())
assert file.stat().st_size<104857600
save(P/'tripo'/'source.json',dict(sha256=sha(file),input=N01,parts=stats,bytes=file.stat().st_size,triangles=len(f),vertices=len(v),mode='geometry only, dressed rest A pose, +Y up +Z forward'))
print('GLB',file.stat().st_size,flush=True)
