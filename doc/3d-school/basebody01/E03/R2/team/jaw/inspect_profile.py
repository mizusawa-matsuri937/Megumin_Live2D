"""Quantify sections from N01 actual mesh. No 3D file I/O."""
from jaw import *
import json,hashlib
def add(v,p):
 q=np.load(p)
 idx=np.searchsorted(sid,q['ids']);assert np.array_equal(sid[idx],q['ids'])
 assert np.array_equal(sv[idx].astype('f'),q['old'])
 v[idx]+=q['new'].astype(float)-q['old'].astype(float)
def crossings(q,z):
 s=q[:,1];r=q[:,0]
 a=np.argsort(s);r=r[a];s=s[a]
 return np.interp(z,s,r)
def sections(v):
 out={}
 for a in (0,15,30,45,60,65,70,75,80,90):
  q=section(v,sf,np.radians(a))
  # Ascending visible branch before the submental tangent.
  q=q[(q[:,1]>930)&(q[:,1]<955.5)&(q[:,0]>12)]
  z=np.arange(937.,955.5,.5)
  out[str(a)]=np.column_stack([z,crossings(q,z)]).tolist()
 return out
def qc(v):
 def area(v):
  a,b,c=v[sf].transpose(1,0,2)
  q=np.cross(b-a,c-a)
  a=np.linalg.norm(q,axis=1)
  return a,q/a[:,None]
 a,n=area(sv);b,m=area(v)
 ratio=b/a;angles=np.rad2deg(np.arccos(np.clip((m*n).sum(1),-1,1)))
 t=np.flatnonzero(np.any(v!=sv,axis=1))
 return dict(global_ids_count=len(sid[t]),peak_displacement_BU=float(np.linalg.norm(v-sv,axis=1).max()),z_limits=sv[t,2].min().item() if len(t)>0 else None,max_rotation_deg=angles.max().item(),faces_over_90deg=int((angles>90).sum()),minimum_area_ratio=ratio.min().item(),maximum_area_ratio=ratio.max().item(),local_faces=len(a),zero_area=int((b==0).sum()),nominal_sections_1e3_BU=sections(v))
if __name__=='__main__':
 rows={'N01':qc(sv)}
 for name in ['A','B','C','D','E','F','G','H','I','J']:
  p=path/('jaw_'+name+'.npz')
  v=sv.copy();add(v,p)
  q=qc(v.astype('f').astype(float));q.update(sha256=hashlib.sha256(p.read_bytes()).hexdigest())
  rows[name]=q
  f=path.parent/'neck/fair.npz'
  if f.is_file():
   add(v,f)
   q=qc(v.astype('f').astype(float))
   rows[name+'+fair']=q
  print(name,q['global_ids_count'],q['max_rotation_deg'],q['minimum_area_ratio'],q['maximum_area_ratio'],q['faces_over_90deg'])
 (path/'profiles.json').write_text(json.dumps(rows,indent=1,allow_nan=False))
