import bpy,json,sys,os,numpy as np,hashlib,gc
from pathlib import Path
sys.dont_write_bytecode=True
P=Path(__file__).resolve().parents[1]; B=P.parent; W=P/'work'; N=B/'E02-neck'; T=P/'team'
def read(p):return json.loads(p.read_text())
def save(p,d):p.write_text(json.dumps(d,ensure_ascii=False,indent=1,default=lambda a:a.tolist(),allow_nan=False)+'\n')
def sha(p):
 with open(p,'rb')as f:return hashlib.file_digest(f,'sha256').hexdigest() if hasattr(hashlib,'file_digest') else hashlib.sha256(f.read()).hexdigest()
def sig(a):return hashlib.sha256(np.ascontiguousarray(a)).hexdigest()
def field(d,k='co',n=3,t='f'):
 a=np.empty(len(d)*n,t);d.foreach_get(k,a);return a.reshape(-1,n) if n>1 else a
def tri(m):return field(m.loop_triangles,'vertices',3,'i')
def coord(o,m=None):
 v=field((m or o.data).vertices);return transform(v,o.matrix_world)
def transform(v,M):
 M=np.array(M)
 return (v@M[:3,:3].T+M[:3,3]).astype('f')
def find(s,key):return next(o for o in s.objects if o.name.startswith(key))
J=read(N/'records/joints.json')
N01='4adcf54e57a2561b6677c9d545cbe837c9e6876bdce745cf8a8524ca31050676'
OUT=P/'model/Megumin_BaseBody_E03.blend'
def load(path=None):
 if not path:
  info=read(B/'CURRENT.json');path=B/info['model']
  assert info['sha256']==N01==sha(path) and sha(N/'records/joints.json')==info['joints_sha256']
 bpy.ops.wm.open_mainfile(filepath=str(path),load_ui=False,use_scripts=False)
 s=bpy.context.scene
 return s,find(s,'E02 | K'),find(s,'04   D02')
def cloth(s):
 out={'shirt':find(s,'E01.K | Practice'),'shorts':find(s,'E01.K | Track'),'cuff':find(s,'E01 | Cuff')}
 for a in 'LR':
  out['glove'+a]=find(s,'Glove.'+a)
  for i,o in enumerate(sorted((o for o in s.objects if o.name.startswith('E01.Court.'+a)),key=lambda o:o.name)):out['shoe'+a+str(i)]=o
 return out
