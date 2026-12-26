import os,sys,tempfile
sys.dont_write_bytecode=True;sys.path.insert(0,os.path.dirname(__file__))
from common import *
sys.path.insert(0,str(B/'E01/src'))
import hair_check
D=P/'tripo'
bpy.ops.wm.open_mainfile(filepath=str(D/'Tripo_P2_five_actions.blend'),load_ui=False,use_scripts=False)
s=bpy.context.scene;r=find(s,'Tripo · Mixamo');m=find(s,'Tripo · P2.0')
q=read(D/'samples.json')
rows={}
with tempfile.TemporaryDirectory(dir=W,prefix='native-') as tmp:
 tempfile.tempdir=tmp;os.environ.update(TMPDIR=tmp,TEMP=tmp,TMP=tmp,CLANG_MODULE_CACHE_PATH=tmp+'/cache')
 Mesh=hair_check._geom().Mesh
 for i,item in enumerate(q):
  s.frame_set(i+1)
  g=bpy.context.evaluated_depsgraph_get();o=m.evaluated_get(g)
  v=coord(o);f=tri(o.data)
  norms=np.linalg.norm(v[f[:,1]]-v[f[:,0]],axis=1)
  if i==0:base=norms
  shape=Mesh(v,f);check=shape.check(shape,ignore_shared=True,overlap_only=True)
  a=dict(nonadjacent=check['contacts'],cross=check['cross'],bounds=[v.min(0),v.max(0)],sha256=sig(v),bone_error=max(float(abs(np.array(p.matrix)-item['matrix'][p.name]).max())for p in r.pose.bones))
  rows[item['id']]=a
  np.savez(W/(item['id']+'-native.npz'),v=v,f=f,points=np.array([[list(r.matrix_world@p.head),list(r.matrix_world@p.tail)] for p in r.pose.bones]),names=list(r.pose.bones.keys()))
  print(item['id'],a['nonadjacent'],a['bone_error'],flush=True)
 save(P/'qa/native.json',dict(file=sha(D/'Tripo_P2_five_actions.blend'),result=rows,restored=rows['T00']['sha256']==rows['T19']['sha256'],method='Blender original Tripo P2 geometry evaluation and separate BVH, no shared vertices. Contacts include individual parts.',actions={a.name:list(a.frame_range) for a in bpy.data.actions}))
