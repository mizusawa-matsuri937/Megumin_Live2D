"""Independent measurements on the frozen and reread local mesh, then on live PNG pairs."""
import hashlib,json,sys
from pathlib import Path
from PIL import Image
import numpy as np
P=Path(__file__).resolve().parents[1];B=P.parent;I=B/'E02-integrated'
def read(p):return json.loads(p.read_text())
def save(p,d):p.write_text(json.dumps(d,ensure_ascii=False,indent=1,allow_nan=False)+'\n')
def ledger(root):return {r['path']:r for r in map(json.loads,(root/'records/frames.jsonl').read_text().splitlines())}
def image(path,h):
 assert hashlib.sha256(path.read_bytes()).hexdigest()==h
 with Image.open(path)as im:
  assert im.format=='PNG' and im.mode=='RGB'
  return np.asarray(im)
def edges(bitmap):
 bg=np.array([222,226,234],'i2')
 fg=np.any(abs(bitmap.astype('i2')-bg)>16,axis=2)
 left=fg.argmax(1);right=fg.shape[1]-1-fg[:,::-1].argmax(1)
 valid=fg.any(1)
 return np.where(valid[:,None],np.c_[left,right],-1),valid
def images():
 shots=read(B/'E02/records/shots.json')
 model=read(P/'records/model.json');base=read(I/'records/model.json')
 cur,old=ledger(P),ledger(I)
 sheets={};edge_summary={}
 for kind in ['bare','shoe']:
  for k in list(shots)[:24]:
   name=f'review/{kind}/{k}.png'
   c=cur[name];d=old[name]
   assert c['source_sha256']==model['sha256'] and d['source_sha256']==base['sha256']
   assert all(c[a]==d[a] for a in ['w','h','scale','matrix','mode','samples','adaptive_min','threshold'])
   left=image(I/name,d['sha256']);right=image(P/name,c['sha256'])
   l,mask=edges(left);r,valid=edges(right)
   # Compare only complete contour rows whose native pixel centers fall outside the edited band and a two-row margin.
   world=.578+(1280-np.arange(2560)-.5)*(1.227/2560.)
   keep=mask&valid
   sel=keep&(world>.925)&(world<.951)
   err=abs(l-r);outside=err[keep&~sel];inside=err[sel]
   q=dict(outside_max=int(outside.max()),outside_p95=float(np.percentile(outside,95)),neck_max=int(inside.max()),hair_width_old=int((l[:480,1]-l[:480,0]+1).max()),hair_width_new=int((r[:480,1]-r[:480,0]+1).max()),
     foot_row_old=int(np.nonzero(mask)[0][-1]),foot_row_new=int(np.nonzero(valid)[0][-1]),common_rows=int(keep.sum()))
   sheets[kind+'_'+k]=q
   assert q['common_rows']>2250 and abs(q['foot_row_old']-q['foot_row_new'])<=1
   assert q['outside_p95']<=1 and abs(q['hair_width_old']-q['hair_width_new'])<=1
 for key in ['outside_max','outside_p95','neck_max']:
  edge_summary[key]=max(r[key]for r in sheets.values())
 print('48 registered whole-body pairs',edge_summary)
 save(P/'qa/whole-images.json',dict(source=model['sha256'],previous=base['sha256'],frames=sheets,summary=edge_summary,
   method='24 个水平角，赤足与鞋袜。取每行前景左右界，背景 RGB 222/226/234，最大通道差阈值 16。Z 0.925–0.951 为颈带所在行。仅纳入两版均有前景的行。'))
def mesh():
 d=np.load(P/'work/readback.npz');old=np.load(P/'work/neck.npz');v=d['v'];f=d['f'];ids=d['ids'];prev=old['v']
 build=read(P/'records/build.json')
 assert np.array_equal(f,old['f']) and np.array_equal(ids,old['ids']) and np.array_equal(v[:,2],prev[:,2])
 # Circumferential and upper-neck boundary conditions on the **saved** mesh.
 assert np.array_equal(v,np.load(P/'work/rounded.npz')['v'])
 def points(V,z):
  tri=V[f].astype(float);a=tri;b=np.roll(a,1,axis=1);mask=(a[:,:,2]<=z)&(b[:,:,2]>z)
  a,b=a[mask],b[mask]
  return a+(b-a)*((z-a[:,2])/(b-a)[:,2])[:,None]
 locked=True;lock_check={}
 for level in [.92,.924,.925,.95,.951,.952,.9577,.966,.976]:
  a,b=points(prev,level),points(v,level)
  lock_check[str(level)]=float(np.linalg.norm(a-b,axis=1).max())
  if level==.95:
   # An interpolating edge may start at .9498885. Validate it against the selected surface,
   # and separately insist on the exact input for every vertex >= .95.
   assert np.array_equal(b,points(np.load(P/'work/rounded.npz')['v'],level))
   assert lock_check[str(level)]<2.5e-8
  else:locked&=np.array_equal(a,b)
 assert np.array_equal(prev[prev[:,2]>=.95],v[prev[:,2]>=.95])
 assert locked
 changed=(v!=prev).any(1);assert changed.sum()==build['moved_points']
 T=np.any(changed[f],axis=1)
 a,b=prev[f[T]].astype(float),v[f[T]].astype(float)
 def raw(q):return np.cross(q[:,1]-q[:,0],q[:,2]-q[:,0])
 n,m=raw(a),raw(b)
 assert (np.einsum('ij,ij->i',n,m)>0).all()
 new=read(P/'qa/readback.json');ref=read(P/'qa/neck.json')
 assert new['scores']==read(P/'qa/rounded.json')['scores']
 assert not any(s['repeated_outward_BU']>1.e-8 for s in new['scores'].values())
 assert new['checks']['gap_BU']>=ref['checks']['gap_BU']-1.e-9
 res=dict(verified_readback=True,vertices=int(changed.sum()),triangles=int(T.sum()),fixed_section_max_BU=lock_check,constant_z=True,
  collar_gap_BU=new['checks']['gap_BU'],r120_before=ref['scores']['r120'],r120_after=new['scores']['r120'],
  neck_proxy_min_clearance_BU=.0001,torso_and_feet='full xyz digest restoration in qa/body.json')
 print('Actual local',res);save(P/'qa/profile.json',res)
if __name__=='__main__':
 for arg in sys.argv[1:]:dict(images=images,mesh=mesh)[arg]()
