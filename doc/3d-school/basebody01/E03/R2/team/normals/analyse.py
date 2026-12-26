"""Evaluate N01 jaw and neck on the same actual crossing segments."""
import numpy as np
from pathlib import Path
import sys,json,tempfile,os
from scipy.spatial import cKDTree
from functools import lru_cache
HERE=Path(__file__).resolve().parent;E=HERE.parents[2];B=E.parent
sys.path.insert(0,str(B/'E01/src'));import hair_check as hc
def unit(v):return v/np.maximum(1e-15,np.linalg.norm(v,axis=-1,keepdims=True))
def normals(v,f):
 t=v[f];a,b,c=t.transpose(1,0,2)
 normal=unit(np.cross(b-a,c-a))
 vn=np.zeros_like(v,dtype='d')
 for j in range(3):
  q=unit(t[:,j-1]-t[:,j]);r=unit(t[:,(j+1)%3]-t[:,j])
  a=np.arccos(np.clip((q*r).sum(1),-1,1))
  np.add.at(vn,f[:,j],normal*a[:,None])
 return unit(vn),normal
def angles(a,b):return np.degrees(np.arccos(np.clip((a*b).sum(1),-1,1)))
def compact(v,f,ids,mask):
 ff=f[mask];ii,ix=np.unique(ff,return_inverse=True)
 return v[ii],ix.reshape(-1,3).astype('i'),ids[ii]
@lru_cache(None)
def load():
 z=np.load(E/'work/head.npz');v=z['v'].astype('d');f=z['f']
 x,y,h=v.T
 face=((x>.013)&(x<.095)&(abs(y)<.044)&(h>.940)&(h<1.002))[f].all(1)
 skip=np.load(B.parent/'assembly02/research/locks/mask.npz')['fi']
 idx=np.searchsorted(z['faces'],skip);face[idx]=False
 h=compact(v,f,z['ids'],face)
 z=np.load(E/'work/shoulder.npz');v=z['v'].astype('d');f=z['f']
 b=compact(v,f,z['ids'],(v[:,2]>.917)[f].all(1))
 return h,b
def interpolate(a,p):
 ab,ac,ap=a[:,1]-a[:,0],a[:,2]-a[:,0],p-a[:,0]
 def dot(y,z):return np.einsum('ij,ij->i',y,z)
 aa=dot(ab,ab);bb=dot(ac,ac);cc=dot(ab,ac);d=dot(ab,ap);e=dot(ac,ap)
 den=aa*bb-cc*cc
 u=(bb*d-cc*e)/den;v=(aa*e-cc*d)/den
 return np.stack([1-u-v,u,v],axis=-1)
def evaluate(file=None):
 (v,f,ids),(b,s,idx)=load();b=b.copy()
 if file:
  j=np.load(file);_,k,ii=np.intersect1d(idx,j["ids"],return_indices=True);b[k]=j["new"][ii]
 mesh=hc._geom().Mesh
 hm=mesh(v,f);bm=mesh(b,s);r,q=hm.check(bm,contact_cap=30000);si=bm.check(bm,ignore_shared=True,overlap_only=True)['contacts']
 i,j=q[:,:2].astype(int).T;hs=f[i];bs=s[j];u=v[hs];w=b[bs]
 seam=hc._seam(u,w)
 p=np.zeros((len(i),3))
 for a,c in [(u,w),(w,u)]:
  k,z=hc._cross_edges(a,c)
  np.add.at(p,k,z*.5)
 hn,hfn=normals(v,f);bn,bfn=normals(b,s)
 wh=interpolate(u,p);wb=interpolate(w,p)
 def ni(base,t,weight):return unit((base[t]*weight[:,:,None]).sum(1))
 nh=ni(hn,hs,wh);nb=ni(bn,bs,wb)
 theta=np.degrees(np.arctan2(p[:,1],p[:,0]-.043))
 def stats(a):
  return dict(zip(('0-25','25-50','50-70','70-90','all'),[np.percentile(a[(abs(theta)>=lo)&(abs(theta)<hi)],[0,50,95,100]).round(2).tolist() for lo,hi in [(0,25),(25,50),(50,70),(70,90),(0,181)]]))
 result=dict(seam=seam,body_self=si,angles=stats(angles(nh,nb)),face_angles=stats(angles(hfn[i],bfn[j])))
 print('geometry',file,r['contacts'],seam['single_loop'],si,result['angles'],flush=True)
 return locals()
if __name__=='__main__':
 with tempfile.TemporaryDirectory(dir=HERE)as tmp:
  tempfile.tempdir=tmp;os.environ.update(TMPDIR=tmp,TEMP=tmp,TMP=tmp,CLANG_MODULE_CACHE_PATH=tmp+'/clang')
  for r in sys.argv[1:]:
   d=evaluate(HERE.parent/'jaw'/(r+'.npz')if r!='base' else None)
   (HERE/(r+'.json')).write_text(json.dumps(d['result'],indent=1))
