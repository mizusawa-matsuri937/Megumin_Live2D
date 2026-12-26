"""Check all stored C01/H02-S retained positions, UV coordinates & triangle corner order."""
from pathlib import Path
import sys,hashlib,bpy,numpy as np,json
sys.dont_write_bytecode=True
D=Path(__file__).resolve().parents[1]
B=D.parent
sys.path.insert(0,str(B/'stageC2-3b/src'))
from shape import gl,sha
s=bpy.context.scene
meta=json.loads((D/'records/reopened.json').read_text())
assert sha(Path(bpy.data.filepath))==meta['sha256']
out={}
def key(prefix):return next(o for o in s.objects if o.name.startswith(prefix))
def check(prefix,glb,patch=False):
 ob=key(prefix);mesh=ob.data
 j,b,at=gl(glb)
 v=np.empty((len(mesh.vertices),3),'f')
 mesh.vertices.foreach_get('co',v.ravel())
 source=at(0)
 f=np.empty(len(mesh.loops),'i');mesh.loops.foreach_get('vertex_index',f)
 f=f.reshape(-1,3)
 uv=np.empty((len(mesh.loops),2),'f');mesh.uv_layers.active.data.foreach_get('uv',uv.ravel())
 tt=at(3).reshape(-1,3);tc=at(2)
 f2=tt
 if patch:
  patcharr=np.load(D/'cuff/body.npz')
  f2=tt[patcharr['keep']]
  m=np.empty(len(f),'i');mesh.polygons.foreach_get('material_index',m)
  assert (m[:len(f2)]==0).all() and (m[len(f2):]==1).all()
  np.testing.assert_array_equal(uv[len(f2)*3:],np.load(D/'cuff/lining_uv.npy')[patcharr['faces'].ravel()])
  delta=0.
  for k in range(0,len(f)-len(f2),60000):
   end=k+60000
   tgt=patcharr['verts'][patcharr['faces'][k:end]]
   delta=max(delta,float(abs(v[f[len(f2):][k:end]]+np.array(ob.location,dtype='f')-tgt).max()))
  assert delta<1.e-7
 dp=du=0.
 for i in range(0,len(f2),110000):
  z=i+110000
  old=f2[i:z].ravel();new=f[i:z].ravel()[:len(old)]
  p=source[old][:,[0,2,1]];p[:,1]*=-1
  dp=max(dp,float(np.abs(v[new]-p).max()))
  u=tc[old];u[:,1]=1-u[:,1]
  du=max(du,float(np.abs(uv[i*3:i*3+len(old)]-u).max()))
 assert dp<1e-7 and du<1e-7,(dp,du)
 out[prefix]=dict(source=sha(glb),checked_triangles=len(f2),max_vertex_change=dp,max_uv_change=du)
 if patch:out[prefix].update(sleeve_max_world_delta=delta,lining_uv_all_corners_equal=True)
 else:assert key('Hand.L').data==ob.data
check('C01',B/'stageC/compatible/C01_blender.glb',True)
check('Hand.R',B/'stageC2-3b/model/H02-S.glb')
g=np.load(D/'records/glove.npz')
o=key('Glove.R');m=o.data;assert m==key('Glove.L').data
co=np.empty_like(g['verts']);ind=np.empty_like(g['faces'])
m.vertices.foreach_get('co',co.ravel());m.loops.foreach_get('vertex_index',ind.ravel())
assert np.array_equal(ind,g['faces']) and np.array_equal(co,g['verts'])
out['G02']=dict(source=sha(D/'records/glove.npz'),triangles=len(ind),identical_positions_and_indices=True)
out['project']=meta['sha256']
(D/'records/roundtrip.json').write_text(json.dumps(out,indent=2)+'\n')
print(out)
