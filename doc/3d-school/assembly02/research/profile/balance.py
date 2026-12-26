"""Head silhouette balance relative to C26B shoulder apices and actual neck contours.
No physical mass/density assumption. Use Blender's exported D02 world vertex coordinates.
"""
from axis import Q,A,O,W,np,json,hashlib
def main():
 v=np.load(W/'head_all.npy')
 d=np.load(W/'body01.npz');b=d['v']
 out={'geometry':'D02 world coordinates, each assembly applies only its own recorded change. C26B shoulders remain unchanged.','shoulders':{},'explanation':'Median of eight midpoints from X-extrema in horizontal vertex bands, thickness ±.001 BU. Height from crown .1H to .8H. Excludes long hair below the head. Used only to estimate visual balance.'}
 for side,sign in [('R',-1),('L',1)]:
  region=b[(abs(b[:,1]-sign*.078)<.0005)&(b[:,2]>.9)]
  out['shoulders'][side]=region[region[:,2].argmax()].tolist()
 mid=(np.array(out['shoulders']['R'])+np.array(out['shoulders']['L']))/2.
 out['shoulder_midpoint']=mid.tolist()
 raw=json.loads((Q/'measure_A02.json').read_text());T=json.loads((A/'records/transforms.json').read_text())
 for tag,tk in [('A01','A01'),('A02','fit')]:
  u=v.copy()
  if tag=='A02':
   p=A/'research/locks/patch.npz'
   d=np.load(p)
   u[d['ids']]=d['v']
   out['locks_patch_sha256']=hashlib.sha256(p.read_bytes()).hexdigest()
  M=np.array(T[tk]);p=u@M[:3,:3].T+M[:3,3];top=p[:,2].max()
  H=(v[:,2].max()-v[1213876,2])*np.linalg.norm(M[:3,0])
  jaw=(v[:,0]>.14)&(abs(v[:,1])<.032)&(v[:,2]>.315)
  chin=p[jaw][p[jaw][:,2].argmin()]
  rows=[]
  for depth in range(1,9):
   z=top-.1*depth*H
   bnd=p[abs(p[:,2]-z)<.001]
   lo,hi=np.min(bnd[:,0]),np.max(bnd[:,0])
   rows.append([depth/10,z,lo,hi,(lo+hi)/2])
  x=float(np.median(np.array(rows)[:,4]));root=raw[tag]['sections'][0][3]
  out[tag]=dict(H_BU=float(H),chin_xyz=chin.tolist(),top_Z=top,head_mid_X=x,shoulder_dx=x-mid[0],root_dx=x-root,root_x=root,mid_stations=rows)
 print('shoulder',mid)
 for k in ['A01','A02']: print(k,{t:v for t,v in out[k].items()if t!='mid_stations'})
 (Q/'balance.json').write_text(json.dumps(out,indent=1)+'\n')
if __name__=='__main__':main()
