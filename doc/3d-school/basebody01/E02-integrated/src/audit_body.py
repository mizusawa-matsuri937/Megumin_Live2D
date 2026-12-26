"""Run after Blender has quit. Entire body surface, including adjacent triangles."""
import sys,os,tempfile,time
from pathlib import Path
import numpy as np
sys.dont_write_bytecode=True
from landmarks import P,R,B,read,write
sys.path[:0]=[str(B/'E02-F01/team/09-geometry'),str(B/'E02/src')]
import inspect_mesh as geometry
from measure import hull
import hashlib
def scan():
 proof=read(P/'qa/reopened.json')
 assert proof['pass_all'] and proof['sha256']==read(P/'records/model.json')['sha256']
 with tempfile.TemporaryDirectory(prefix='audit-',dir=P/'work')as work:
  os.environ.update(TMPDIR=work,TMP=work,TEMP=work,CLANG_MODULE_CACHE_PATH=work+'/modules')
  geometry.audit.QA=Path(work)
  with geometry.audit.kernel()as kernel:
   q=geometry.body(kernel,P/'work/reopen.npz')
 q['source_sha256']=proof['sha256']
 assert q['ok'] and q['all_intersections']==0 and q['euler']==2 and q['face_components']==q['vertex_components']==1
 assert q['orientation']=='outward' and q['patch_embedding']['ok'] and q['baseline']['folds_over_150_identical']
 assert q['vertex_sha256']==proof['hashes']['xyz'] and q['face_sha256']==proof['hashes']['triangles']
 assert q['face_sha256']==read(R/'team/06/reopen-body.json')['face_sha256']
 for k in ('boundary_edges','nonmanifold_edges','inconsistent_winding_edges','zero_area_faces','duplicate_faces','duplicate_vertices','loose_vertices'):
  assert not q[k],k
 write(P/'qa/body.json',q)
 # All sections outside the transferred foot patches are proven unchanged by the full E02 digest restoration.
 measurements=read(B/'E02/records/bilateral.json')
 patch=read(P/'team/02/support.json')
 measurements.update(model=proof['sha256'],foot=patch['foot'],stance=patch['stance'])
 measurements['sections'].update(patch['sections'])
 measurements['method']='肩颈、上肢、膝和 Z≥0.28 由 E02 等值区域继承。足踝用 R2 同点号回读，本版按完整三角面复算均匀体心与近地凸包。'
 with np.load(P/'work/reopen.npz')as data:
  vertices=data['V']
  assert hashlib.sha256(vertices).hexdigest()==proof['hashes']['xyz']
  contact=vertices[vertices[:,2]<=vertices[:,2].min()+.00001].astype(float)
 assert len(contact)==patch['stance']['sole_vertices']==248
 outline=hull(contact[:,:2]);c=np.asarray(q['uniform_volume_center_BU'])
 a=np.roll(outline,-1,0)-outline;b=c[:2]-outline
 margin=float(((a[:,0]*b[:,1]-a[:,1]*b[:,0])/np.linalg.norm(a,axis=1)).min())
 assert abs(margin-patch['stance']['margin'])<1e-8 and margin>0
 measurements['stance'].update(uniform_body_centroid=c.tolist(),margin=margin,hull=outline.tolist())
 write(P/'records/bilateral.json',measurements)
 print('Checked',q['vertices'],q['faces'],q['all_intersections'],'intersections. Sample count', len(contact),'margin',margin)
if __name__=='__main__':scan()
