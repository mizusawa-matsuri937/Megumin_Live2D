"""Static closed-mesh verification on the face sequence exported after reopening."""
from pathlib import Path
import hashlib,json,sys,tempfile,os
import numpy as np
sys.dont_write_bytecode=True
P=Path(__file__).resolve().parents[1]
B=P.parent;I=B/'E02-integrated'
sys.path[:0]=[str(B/'E02-F01/team/09-geometry'),str(B/'E02/src')]
import inspect_mesh as qa
from measure import hull,report,cross
def read(p):return json.loads(p.read_text())
def write(p,a):p.write_text(json.dumps(a,indent=1,allow_nan=False,ensure_ascii=False)+'\n')
def sha(a):return hashlib.sha256(np.ascontiguousarray(a)).hexdigest()
def main():
 rep=read(P/'qa/reopened.json');key=rep['sha256'];prev=read(I/'qa/body.json')
 assert rep['pass_all'] and key==read(P/'records/model.json')['sha256']
 with np.load(P/'work/body.npz') as data:V,F=data['V'],data['F']
 with tempfile.TemporaryDirectory(prefix='geometry-',dir=P/'work')as work:
  os.environ.update(TMPDIR=work,TMP=work,TEMP=work,CLANG_MODULE_CACHE_PATH=work+'/modules')
  qa.audit.QA=Path(work)
  with qa.audit.kernel()as lib:t=qa.scan(lib,V,F,True)
 t['source_sha256']=key;t['baseline']='../E02-integrated/qa/body.json'
 assert t['ok'] and t['orientation']=='outward' and t['face_components']==t['vertex_components']==1 and t['euler']==2
 for name in ['vertices','faces','edges','all_intersections','nonmanifold_edges','duplicate_vertices','duplicate_faces','boundary_edges',
    'inconsistent_winding_edges','zero_area_faces','loose_vertices','dihedral_over_150','face_sha256']:
  assert t[name]==prev[name],(name,t[name],prev[name])
 assert t['locations']['fold_over_150']==prev['locations']['fold_over_150']
 assert t['vertex_sha256']==rep['hashes']['xyz']==sha(V) and t['face_sha256']==rep['hashes']['triangles']==sha(F)
 delta=np.load(P/'records/neck-delta.npz');restored=V.copy()
 assert np.array_equal(V[delta['ids']],delta['new'])
 restored[delta['ids']]=delta['old']
 assert sha(restored)==prev['vertex_sha256']
 t['restored_xyz']=sha(restored);del restored
 print('BODY',t['vertices'],t['faces'],'intersections',t['all_intersections'],flush=True)
 write(P/'qa/body.json',t)
 d=read(I/'records/bilateral.json');d['model']=key
 local=np.load(P/'work/readback.npz');lv=local['v'];lf=local['f']
 assert np.array_equal(lv,V[local['ids']]) and np.array_equal(local['ids'][lf],F[local['faces']])
 for level,label in [(.936,'neck_base'),(.950,'upper_neck')]:
  metric=report(cross(lv,lf,level))
  assert abs(d['sections'][label]['z']-level)<1e-6
  if level==.950:
   assert np.allclose(metric['min'],d['sections'][label]['min'],atol=1e-7)
   assert np.allclose(metric['max'],d['sections'][label]['max'],atol=1e-7)
  d['sections'][label]=dict(z=level,**metric)
 low=V[V[:,2]<=V[:,2].min()+.00001].astype(float);H=hull(low[:,:2]);s=d['stance']
 assert len(low)==s['sole_vertices'] and np.allclose(H,s['hull'],atol=1e-8)
 c=np.asarray(t['uniform_volume_center_BU']);u=np.roll(H,-1,axis=0)-H;v=c[:2]-H
 margin=float(((u[:,0]*v[:,1]-u[:,1]*v[:,0])/np.linalg.norm(u,axis=1)).min())
 assert margin>0 and abs(margin-s['margin'])<.0005
 s.update(uniform_body_centroid=c.tolist(),margin=margin)
 d['method']='N01 实际回读后重算 Z=.936 / .950 两处颈截面和全身均匀体积形心。其余区域与整合版完全相同。'
 write(P/'records/bilateral.json',d)
if __name__=='__main__':main()
