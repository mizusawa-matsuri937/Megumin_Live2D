from pathlib import Path
import numpy as np
from scipy.ndimage import gaussian_filter1d
from scipy.spatial import cKDTree
from scipy.sparse import coo_matrix,diags
import json
P=Path(__file__).resolve().parents[1];W=P/'work'
base=[np.load(W/f'{k}.npz') for k in 'LR']
source=np.load(P/'records/reference.npz')
def local(v,s=1):return v.astype(float)*[1000,1000*s,1000]-[0,66.7 if s==1 else 67.4,18]
def world(v,s=1):return ((v+[0,66.7 if s==1 else 67.4,18])*[.001,.001*s,.001]).astype('f')
def ease(x,a,b):
 t=np.clip((x-a)/(b-a),0.,1.)
 return t*t*(3-2*t)
def smooth(y,width):return gaussian_filter1d(y,width,axis=0,mode='nearest')
def unit(n):return n/np.maximum(np.linalg.norm(n,axis=-1,keepdims=True),1e-13)
def norms(v,f):
 a,b,c=v[f].transpose(1,0,2);n=np.cross(b-a,c-a)
 r=np.zeros_like(v);np.add.at(r,f,n[:,None,:]);return unit(r)
def adjacency(v,q):
 a=q.ravel();b=np.roll(q,1,1).ravel()
 g=coo_matrix((np.ones(len(a)),(a,b)),shape=(len(v),len(v))).tocsr();g=g+g.T;return diags(1/np.asarray(g.sum(axis=1)).ravel())@g
def relax(d,g,k):
 for _ in range(k):d=.45*d+.55*(g@d)
 return d
def section(v,f,levels,dim=2):
 # Exact line intersections of a triangular surface with a stack of parallel planes.
 pair=np.stack([f.ravel(),np.roll(f,-1,1).ravel()],1);a,b=pair.T
 valid=(v[a,dim]<v[b,dim]);a,b=a[valid],b[valid]
 start,end=np.searchsorted(levels,v[a,dim]),np.searchsorted(levels,v[b,dim])
 n=end-start;sel=np.repeat(np.arange(len(n)),n)
 ix=np.arange(len(sel))+np.repeat(start-n.cumsum()+n,n)
 p,r=v[a[sel]],v[b[sel]]
 q=p+(r-p)*((levels[ix]-p[:,dim])/(r[:,dim]-p[:,dim]))[:,None]
 lo=np.full((len(levels),3),np.inf);hi=-lo
 np.minimum.at(lo,ix,q);np.maximum.at(hi,ix,q)
 return np.c_[lo,hi]
if __name__=='__main__':
 v=local(base[0]['v']);r=local(base[1]['v'],-1);z=np.array([1,4,8,12,16,20,25,30,40,50,60,70,80,90,110,130,150,175,190,210,230,250,270,300])
 print('opposite',np.percentile(cKDTree(v).query(r[r[:,2]<190])[0],[0,50,90,100]))
 print(np.round(section(v,base[0]['f'],z)[:,[2,0,3,1,4]],2))
