"""Re-index geometry only. Original C2-4 objects, lights and packed images stay in Blender."""
import numpy as np,struct,json,sys,os,hashlib
from pathlib import Path
D=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(D.parent/'stageC2-3b/src'))
from shape import gl,sha
src=D.parent/'stageC/compatible/C01_blender.glb'
assert sha(src)=='6c7467e69b9d4dfa1a3d3dd5a92c3c8d57d93d5d6894d2f7e169d38884bd864b'
work=Path(os.environ['C25_TMP'])
file=D.parent/'stageC2-4/cuff/body.npz'
a=np.load(file)
cut=np.load(D/'fit/cut.npz');br=np.load(D/'fit/bridge.npz');core=np.load(D/'records/core.npz')
j,b,at=gl(src)
node=j['nodes'][0]
tr=np.array(node['translation'])
base_faces=len(at(3))//3
keep=np.zeros(base_faces,bool);keep[a['keep']]=True
keep[cut['removed']]=False;keep[3759463:3759473]=False
f=at(3).reshape(-1,3)[keep]
np.save(work/'retained.npy',np.flatnonzero(keep).astype('i'))
used=np.zeros(len(at(0)),bool);used[f.ravel()]=True
# Preserve the source indexing including original UV boundaries.
n0=len(a['verts']);n1=n0+len(core['verts'])
sid=np.r_[a['seam_local'],br['old_local']+n1]
raw=np.r_[a['seam_original'],br['old_original']]
missing=~used[raw]
if missing.any():
 pos=at(0);cand=np.flatnonzero(used)
 want={tuple(pos[i]) for i in raw[missing]}
 dic={tuple(pos[i]):i for i in cand[(pos[cand,1]>.51)] if tuple(pos[i]) in want}
 raw[missing]=[dic[tuple(pos[i])] for i in raw[missing]]
assert used[raw].all()
old=np.cumsum(used,dtype=np.int32)-1
v=np.vstack([a['verts'],core['verts'],br['verts']])
t=np.vstack([a['faces'],core['faces']+n0,br['faces']+n1]).astype('i')
q=(v[:,[0,2,1]]*[1,1,-1]-tr).astype('f')
assert abs(q[sid]-at(0)[raw]).max()<1.e-7
cs=br['core_local']+n1;co=br['core_original']+n0
assert np.max(abs(q[cs]-q[co]))<1e-7
add=np.ones(len(v),bool);add[sid]=False;add[cs]=False
ix=np.cumsum(add,dtype=np.int32)-1+int(used.sum())
ix[sid]=old[raw];ix[cs]=ix[co]
m=np.concatenate([old[f],ix[t]]).astype('<u4')
e1=q[t[:,1]].astype('d')-q[t[:,0]]
e2=q[t[:,2]].astype('d')-q[t[:,0]]
norm=np.cross(e1,e2);norm/=np.linalg.norm(norm,axis=1)[:,None]
vn=np.zeros_like(q)
for k in range(3): np.add.at(vn,t[:,k],norm)
vn[co]+=vn[cs];vn/=np.maximum(np.linalg.norm(vn,axis=1)[:,None],1.e-10)
pp=np.concatenate((at(0)[used],q[add]))
nn=np.concatenate((at(1)[used],vn[add]))
uvall=np.concatenate((at(2)[used],np.zeros((sum(add),2),'f')))
del old,ix
assert len(pp)==len(nn)==len(uvall) and np.isfinite(nn).all()
for key in ['images','textures','samplers','materials']:j.pop(key)
j['meshes'][0]['primitives'][0].pop('material')
j['bufferViews']=j['bufferViews'][3:]
for ac in j['accessors']:ac['bufferView']-=3
payload=[];pos=0
for k,ary in enumerate([pp,nn,uvall,m.ravel()]):
 a0=j['accessors'][k];view=j['bufferViews'][a0['bufferView']]
 if k==0:a0.update(min=pp.min(0).tolist(),max=pp.max(0).tolist())
 a0['count']=len(ary);view.update(byteOffset=pos,byteLength=ary.nbytes)
 pos+=ary.nbytes;payload.append(memoryview(ary))
j['buffers'][0]['byteLength']=pos
meta=json.dumps(j,separators=(',',':')).encode();meta+=b' '*(-len(meta)%4)
target=work/'body25.glb'
with target.open('wb') as o:
 o.write(struct.pack('<4sIII4s',b'glTF',2,28+len(meta)+pos,len(meta),b'JSON'));o.write(meta);o.write(struct.pack('<I4s',pos,b'BIN\0'))
 for p in payload:o.write(p)
assert target.stat().st_size==28+len(meta)+pos
record=dict(C01=sha(src),cuff=sha(file),intermediate=sha(target),retained=len(f),removed=base_faces-len(f),added=len(t),triangles=len(m),vertices=len(pp),seam_count=len(sid),seam_uv_representatives_reassigned=int(missing.sum()),source_translation=tr.tolist(),last_indices=m[-4:].tolist(),first_patch=m[len(f):len(f)+4].tolist(),lining=len(a['faces']),core_faces=len(core['faces']),transition=len(br['faces']),core_seam=len(cs),original_c24=sha(D.parent/'stageC2-4/model/Megumin_School_C24_H02S.blend'),discarded_island=[3759463,3759472],bridge=sha(D/'fit/bridge.npz'),core=sha(D/'records/core.npz'))
print(record)
(work/'body.json').write_text(json.dumps(record,indent=2)+'\n')
