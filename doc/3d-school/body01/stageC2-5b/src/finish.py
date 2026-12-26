"""Area-aware shading normals and subtriangle dye boundaries. Geometry positions are never moved."""
from pathlib import Path
import json,os,numpy as np
from scipy.sparse import csr_matrix
W=Path(os.environ['C25B_TMP'])
D=Path(__file__).resolve().parents[1]
def normalize(v):
 return v/np.maximum(np.linalg.norm(v,axis=1,keepdims=True),1.e-18)
def main():
 host=np.load(W/'assembled.npz')
 names=host['keys'].tolist()
 v=host['co'];z=host['zone']
 # Keep UV seams, but accumulate normals and interpolate colour on the continuous surface.
 _,ids,ix=np.unique(np.ascontiguousarray(v).view('V12').ravel(),return_index=True,return_inverse=True)
 n=len(ids);f=ix.astype('i')[host['faces']];v=v[ids]
 norm=np.zeros((n,3),'d')
 for base in range(0,len(f),200000):
  t=f[base:base+200000]
  a,b,c=v[t].astype('d').transpose(1,0,2)
  face=normalize(np.cross(b-a,c-a))
  for i in range(3):
   p=v[t[:,i]];r=v[t[:,i-1]]-p;s=v[t[:,(i+1)%3]]-p
   w=np.arccos(np.clip(np.einsum('ij,ij->i',normalize(r),normalize(s)),-1.,1.))
   np.add.at(norm,t[:,i],w[:,None]*face)
 norm=normalize(norm)
 # A very small bilateral normal pass removes triangulation noise. Keep angular details.
 idx=np.r_[f.ravel(),f[:,[1,2,0]].ravel()]
 j=np.r_[f[:,[1,2,0]].ravel(),f.ravel()]
 step=csr_matrix((np.ones(len(j),dtype='f'),(idx,j)),shape=(n,n))
 del idx,j
 step.data[:]=1.
 deg=np.asarray(step.sum(axis=1))
 for k in range(2):
  avg=step@norm/np.maximum(deg,1)
  amt=np.clip((np.linalg.norm(avg,axis=1,keepdims=True)-.945)/.052,0,1)
  norm=normalize(norm+.55*amt*(avg-norm))
 assert np.all(np.isfinite(norm)) and np.min(np.linalg.norm(norm,axis=1))>.98
 np.save(W/'normals.npy',norm[ix].astype('f'))
 print('Shading normals',len(ix),'positions',n,flush=True)
 # Only the few rings near a material transition need a mixing coordinate.
 lo=np.full(n,255,'u1');hi=np.zeros(n,'u1')
 for k in range(3):
  np.minimum.at(lo,f[:,k],z.astype('u1'));np.maximum.at(hi,f[:,k],z.astype('u1'))
 seam=lo!=hi
 take=seam[f].any(1)
 for _ in range(2):
  seam[f[take]]=True;take=seam[f].any(1)
 face_ids=np.flatnonzero(take);pts,ft=np.unique(f[take].ravel(),return_inverse=True);ft=ft.reshape(-1,3)
 nn=len(pts);c=len(names)
 p=np.zeros((nn,c),'f')
 for j in range(3):np.add.at(p,(ft[:,j],z[take]),1.)
 p/=np.maximum(p.sum(1,keepdims=True),1.)
 local=step[pts,:][:,pts];deg=np.asarray(local.sum(1)).clip(1)
 # Combined surface colour field. Only real, adjacent material regions participate.
 for i in range(4):p+=.73*(local@p/deg-p)
 # On the planar waist opening, preserve the two swept edges of the broad central fold.
 x,y,h=((v[pts]+host['offset'])*1000.).T
 a,b=names.index('skirt'),names.index('skirt_inner')
 k=(h>=660.5)&(h<=670.)&(abs(y)<26)&(x>77)&(p[:,a]+p[:,b]>.9999)
 cut=np.minimum(y+16.53+.218*(h-661.),20.31+.124*(h-661.)-y)
 w=np.clip((h-660.5)/1.65,0,1)*k
 p[:,b]=p[:,b]*(1-w)+w*np.clip(.5+.47*cut,0.,1.);p[:,a][k]=1.-p[k,b]
 # Keep the zone list editable while avoiding a stair step at sub-pixel dye transitions.
 score=p[ft].sum(1)
 ab=np.argpartition(-score,1,axis=1)[:,:2]
 ab.sort(1)
 aa,bb=ab.T
 weight=p[ft,bb[:,None]]/np.maximum(1.e-8,p[ft,bb[:,None]]+p[ft,aa[:,None]])
 keep=(weight.max(1)>.28)&(weight.min(1)<.72)
 mix_id=(aa*c+bb)
 # Avoid creating a separate node graph for an accidental single-pixel material junction.
 keep &= np.bincount(mix_id)[mix_id]>=8
 base=np.array(z,'i')
 base[face_ids[~keep]]=np.where(weight[~keep].mean(1)>.5,bb[~keep],aa[~keep])
 ids=face_ids[keep].astype('i')
 pairs,k=np.unique(ab[keep],axis=0,return_inverse=True)
 print('Transitions',len(ids),'pairs',len(pairs),[(names[a],names[b],int(j)) for (a,b),j in zip(pairs,np.bincount(k))])
 base[ids]=len(names)+k
 np.savez_compressed(W/'mix.npz',ids=ids,weights=weight[keep],pairs=pairs.astype('i'),assigned=base.astype('u1'))
if __name__=='__main__':main()
