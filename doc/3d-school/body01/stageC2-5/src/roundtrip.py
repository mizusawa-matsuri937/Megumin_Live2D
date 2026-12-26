"""Verify the saved Blender file against its inputs, including every corner of the new pieces."""
from pathlib import Path
import sys
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from parts import *
sys.path.insert(0,str(B/'stageC2-3b/src'))
from shape import gl
s=bpy.context.scene;src=Path(bpy.data.filepath)
C4=B/'stageC2-4'
spec=read(D/'records/assembly.json')
old=read(C4/'records/assembly.json')
rec=spec['body']
assert src.samefile(D/'model/Megumin_School_C25_Upper.blend')
assert s.name==spec['scene'] and len(bpy.data.scenes)==1 and s.camera.name=='C25  |  front'
assert s.render.engine=='CYCLES' and s.view_settings.view_transform=='Standard'
meshes=[o for o in s.objects if o.type=='MESH']
assert spec['objects']=={o.name:len(o.data.polygons) for o in meshes}
assert not any(o.hide_render or o.modifiers for o in meshes)
images={im.name:list(im.size) for im in bpy.data.images if im.packed_file}
assert images==dict(old['maps'])==dict(spec['images'])
cams=read(D/'records/cameras.json')
for k,r in cams.items():
 o=s.objects['C25  |  '+k]
 assert np.max(abs(np.asarray(o.location)-r['pos']))<1.e-7
 assert abs(o.data.ortho_scale-r['ortho'])<1.e-7 and list(o['pixels'])==r['px']
print('Cameras and maps OK',flush=True)
def get(prefix):return next(o for o in meshes if o.name.startswith(prefix))
def arr(seq,key,n,dt):
 v=np.empty((len(seq),n),dt);seq.foreach_get(key,v.ravel());return v
def data(ob):
 m=ob.data
 v=arr(m.vertices,'co',3,'f')
 f=arr(m.loops,'vertex_index',1,'i').reshape(-1,3)
 z=arr(m.polygons,'material_index',1,'i').ravel()
 uv=arr(m.uv_layers.active.data,'uv',2,'f').reshape(-1,3,2)
 assert np.isfinite(uv).all() and np.isfinite(v).all()
 return v,f,z,uv
def carrier():
 host=get('C25  |  校服');v,f,z,uv=data(host)
 _,n,c,d=list(host['face_starts'])
 assert len(f)==rec['triangles'] and len(v)==rec['vertices']
 path=B/'stageC/compatible/C01_blender.glb'
 assert sha(path)==rec['C01']
 j,b,at=gl(path)
 raw=at(3).reshape(-1,3)
 keep=np.zeros(len(raw),bool);keep[np.load(C4/'cuff/body.npz')['keep']]=True
 keep[np.load(D/'fit/cut.npz')['removed']]=False;keep[3759463:3759473]=False
 raw=raw[keep]
 assert len(raw)==n==3613897 and (z[:n]==0).all()
 dp=du=0.
 for i in range(0,n,100000):
  end=min(i+100000,n)
  u=at(2)[raw[i:end]];u[:,:,1]=1-u[:,:,1]
  p=at(0)[raw[i:end]][:,:,[0,2,1]];p[:,:,1]*=-1
  dp=max(dp,float(abs(p-v[f[i:end]]).max()))
  du=max(du,float(abs(u-uv[i:end]).max()))
 assert dp==du==0,(dp,du)
 del j,b,at,raw
 loc=np.asarray(host.location,dtype='f')
 out={'retained_faces':n,'retained_position_error':dp,'retained_uv_error':du,'imported_normals':host.data.has_custom_normals}
 join=np.load(D/'records/join.npz')
 va=arr(host.data.attributes['C24_Boundary'].data,'color',4,'f')
 rm=arr(host.data.attributes['C24_RoughMetal'].data,'vector',2,'f')
 for k,path,i,end in [('lining',C4/'cuff/body.npz',n,c),('core',D/'records/core.npz',c,d),('bridge',D/'fit/bridge.npz',d,len(f))]:
  a=np.load(path)
  p=a['verts'];t=a['faces']
  lut=np.full(len(p),-1,'i');lut[t.ravel()]=f[i:end].ravel()
  assert lut.min()>=0 and np.array_equal(lut[t],f[i:end])
  dx=float(np.max(abs(v[lut]+loc-p)))
  assert dx<1.e-7,(k,dx)
  if k=='lining':
   u=np.load(C4/'cuff/lining_uv.npy')[t]
   assert (z[i:end]==1).all()
  else:
   u=np.load(D/'fit/core_uv.npy') if k=='core' else a['uv']
   u[:,:,0]+=1 if k=='core' else 2
   assert np.array_equal(z[i:end],2+a['zone'])
   if k=='bridge':
    assert np.array_equal(va[lut],join[k][:,[0,1,2,5]]) and np.array_equal(rm[lut],join[k][:,3:5])
  assert np.array_equal(uv[i:end],u)
  out[k]=dict(triangles=len(t),uv_exact=True,max_world_error=dx)
 return out
c=carrier()
print('Carrier OK',c,flush=True)
pieces={}
for o in meshes:
 if not o.get('source_part'):continue
 k=o['source_part'];idx=o['layer']
 assert o['source_sha256']==spec['pieces'][k]==sha(path_for(k))
 v,f,z,uv=data(o)
 q=np.load(path_for(k));p=q['verts'];t=q['faces'];u=q['uv']
 if k=='cord':
  take=q['part']==idx
  ix,inv=np.unique(t[take].ravel(),return_inverse=True)
  p=p[ix];t=inv.reshape(-1,3);u=u[take];ms=q['part'][take]
 else:ms=q['zone']
 assert np.array_equal(v,p) and np.array_equal(f,t) and np.array_equal(z,ms) and np.array_equal(uv,u),o.name
 assert np.array_equal(np.array(o.matrix_world),np.eye(4))
 pieces[o.name]=dict(type=k,triangles=len(f),equal_position_face_zone_uv=True)
assert len(pieces)==12
binding,=[o for o in meshes if o.get('source_part')=='binding']
m=binding.data.materials[0]
assert m.users==1 and not any(n.type=='ATTRIBUTE' for n in m.node_tree.nodes)
assert next(n for n in m.node_tree.nodes if n.type=='OUTPUT_MATERIAL').inputs[0].links[0].from_node.type=='BSDF_PRINCIPLED'

delta={}
for side in 'RL':
 for nm,tp in [('Hand','hand'),('Glove','glove')]:
  ob=get(nm+'.'+side)
  diff=float(np.max(abs(np.asarray(ob.matrix_world)-old['transform'][side][tp])))
  assert diff==0 and ob.data==get(nm+'.R').data
  delta[ob.name]=diff
shot=dict(file=src.name,sha256=sha(src),bytes=src.stat().st_size,blender=bpy.app.version_string,scene=s.name,mesh_count=len(meshes),triangles=sum(spec['objects'].values()),carrier=c,accessories=pieces,frozen_transforms_max_error=delta,packed=images,viewports=len(cams),cameras=sum(o.type=='CAMERA' for o in s.objects),lamps=sum(o.type=='LIGHT' for o in s.objects))
(D/'records/reopened.json').write_text(json.dumps(shot,ensure_ascii=False,indent=2)+'\n')
print('Fully checked',len(meshes),shot['triangles'],shot['sha256'])
