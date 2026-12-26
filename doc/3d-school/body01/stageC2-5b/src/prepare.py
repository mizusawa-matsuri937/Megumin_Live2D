"""Preserve immutable C25 loop and point records. Replace one waist patch. Map the clothing by actual surface."""
from pathlib import Path
import json,numpy as np,os,sys,hashlib
D=Path(__file__).resolve().parents[1]
W=Path(os.environ['C25B_TMP'])
sys.path.insert(0,str(D/'materials'))
import palette,selected
test='--draft' in sys.argv
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
keys=list(selected.settings)
def read():
 host=np.load(W/'host.npz')
 patch=D/'fit'/('trial.npz' if test and not (D/'fit/patch.npz').exists() else 'patch.npz')
 a=np.load(patch)
 areas=[D/'cloth/regions.npz',D/'legs/regions.npz']
 z0=host['zone']
 n=int(sum(z0==0));assert n==3613897 and not z0[:n].any()
 zones=np.full(n,-1,'i2')
 for p in areas:
  k=np.load(p)
  lut=np.array([-1 if s=='leg' else keys.index(s) for s in k['keys']])
  zones[k['ids']]=lut[k['zone']]
 assert zones.min()>=0
 keep=np.ones(len(z0),bool);keep[a['removed']]=False
 old=np.isin(zones,[keys.index(n) for n in ('belt','buckle')]) & keep[:n]
 print('Residual legacy belt',sum(old))
 if np.any(old):zones[old]=keys.index('coat')
 z=np.array([-1,keys.index('lining'),keys.index('coat'),keys.index('skirt'),keys.index('skin')],dtype='i2')[z0]
 # Separate the neck and legs by their true location, leaving the hands and gloves alone.
 neck=(z0==4)
 yskin=np.flatnonzero(zones==keys.index('skin'))
 mid=host['verts'][host['faces'][yskin]].mean(1)
 zones[yskin[mid[:,2]>.90]]=keys.index('neck')
 z[:n]=zones
 z[neck]=keys.index('neck')
 patch_z=np.array([keys.index('coat'),keys.index('skirt')],dtype='i2')[a['zone']]
 # The central reverse pleat continues up to just under the leather.
 x,y,h=(a['verts'][a['faces']].mean(1)*1000.).T
 folded=(h<675.) & (y>-16.53-.218*(h-661.)) & (y<20.31+.124*(h-661.)) & (a['zone']==1)
 patch_z[folded]=keys.index('skirt_inner')
 zz=np.r_[z[keep],patch_z]
 f=host['faces'][keep].astype('i')
 used=np.zeros(len(host['verts']),bool);used[f]=True
 local,orig=a['seam_local'],a['seam_original']
 assert np.allclose(host['verts'][orig],a['verts'][local],rtol=0,atol=1.e-7)
 miss=~used[orig]
 if np.any(miss):
  p=host['verts'];u=np.flatnonzero(used&(p[:,2]>.65)&(p[:,2]<.71))
  w={tuple(p[x]):x for x in u}
  orig[miss]=[w[tuple(p[x])]for x in orig[miss]]
 assert used[orig].all()
 lut=np.cumsum(used,dtype='i')-1
 add=np.ones(len(a['verts']),bool);add[local]=False
 idx=np.cumsum(add,dtype='i')-1+int(used.sum());idx[local]=lut[orig]
 f=np.r_[lut[f],idx[a['faces']]]
 co=np.r_[host['local'][used],(a['verts'][add]-host['translation']).astype('f')]
 uv=a['uv'].copy();uv[:,:,0]+=3.
 uv=np.r_[host['uv'][keep],uv].astype('f')
 assert len(zz)==len(f)==len(uv) and f.min()==0 and f.max()==len(co)-1
 rec=dict(host_source='Megumin_School_C25_Upper.blend',host_sha256=json.loads((D.parent/'stageC2-5/records/reopened.json').read_text())['sha256'],source_faces=len(z0),kept=int(keep.sum()),removed=int((~keep).sum()),vertices=len(co),patch_faces=len(a['faces']),triangles=len(f),join_edges=len(local),reassigned_seam_representatives=int(miss.sum()),inputs={str(p.relative_to(D)):sha(p)for p in [patch]+areas},zones={s:int(c) for s,c in zip(keys,np.bincount(zz,minlength=len(keys)))},belt_residual_reclassified=int(np.sum(old)))
 print(rec,flush=True)
 np.savez(W/'assembled.npz',co=co,faces=f,zone=zz,keys=np.array(keys),uv=uv,offset=host['translation'])
 if not test:
  np.save(D/'records/patch_zones.npy',patch_z.astype('u1'))
  np.savez_compressed(D/'records/zones.npz',keys=np.array(keys),zone=zones.astype('u1'))
  (D/'records/carrier.json').write_text(json.dumps(rec,indent=2))
  np.savez(W/'source_map.npz',used=used,keep=keep,lut=lut,idx=idx)
if __name__=='__main__':read()
