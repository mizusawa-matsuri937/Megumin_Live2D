"""Read the C25 host in memory, sample the original 4K atlas and construct exact seam adjacency."""
from pathlib import Path
import os,io,json,struct,hashlib,sys,numpy as np
from scipy.ndimage import map_coordinates
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import connected_components
from PIL import Image
D=Path(__file__).resolve().parent
INPUT=Path(os.environ['C25B_TMP'])/'host.npz'
GLB=D.parents[1]/'stageC/compatible/C01_blender.glb'
def tex(index):
 with GLB.open('rb') as st:
  st.seek(12)
  size,j=struct.unpack('<I4s',st.read(8))
  d=json.loads(st.read(size))
  k=d['images'][d['textures'][index]['source']]['bufferView']
  r=d['bufferViews'][k]
  st.seek(8+r.get('byteOffset',0),1)
  return np.asarray(Image.open(io.BytesIO(st.read(r['byteLength']))))
def read():
 src=np.load(INPUT)
 ids=np.flatnonzero(src['zone']==0).astype('i')
 assert len(ids)==3613897
 v=src['verts'];f=src['faces'][ids]
 v=v[:f.max()+1]
 uv=src['uv'][ids].mean(1,dtype=np.float32)
 uv[:,1]=1-uv[:,1]
 uv=uv[:,::-1].T.copy()*4096-.5
 def sample(a):return map_coordinates(a,uv,mode='grid-wrap',order=1,output=np.uint8)
 rgb=np.stack([sample(c) for c in tex(1).transpose(2,0,1)],1)
 mr=tex(2);rough=sample(mr[:,:,1]);metal=sample(mr[:,:,2])
 del uv,mr
 p=v[f].mean(1)*1000.
 norm=np.cross(v[f[:,1]]-v[f[:,0]],v[f[:,2]]-v[f[:,0]])
 area=np.linalg.norm(norm,axis=1)
 norm/=np.maximum(area[:,None],1e-14)
 return ids,v,f,p,norm,rgb,rough,metal,area
def graph(v,f):
 order=np.lexsort((v[:,2],v[:,1],v[:,0]))
 u=np.empty(len(v),'i')
 u[order]=np.r_[True,(v[order[1:]]!=v[order[:-1]]).any(1)].cumsum()-1
 t=u[f]
 dead=((t[:,0]==t[:,1])|(t[:,1]==t[:,2])|(t[:,2]==t[:,0]))
 slots=np.empty(t.shape,np.uint64)
 for i,j in [(0,1),(1,2),(2,0)]:slots[:,i]=(np.minimum(t[:,i],t[:,j]).astype(np.uint64)<<32)|np.maximum(t[:,i],t[:,j]).astype(np.uint64)
 slots[dead]=2**64-1
 q=slots.ravel()
 order=np.argsort(q,kind='quicksort').astype('i')
 values=q[order]
 pairs=(values[1:]==values[:-1])&(values[1:]!=2**64-1)
 a,b=order[:-1][pairs],order[1:][pairs]
 adj=np.broadcast_to(np.arange(len(f),dtype='i')[:,None],f.shape).copy().ravel()
 adj[a]=b//3;adj[b]=a//3
 return adj.reshape(-1,3),dead
def components(adj,labels):
 l=np.broadcast_to(np.arange(len(adj),dtype='i')[:,None],adj.shape)
 same=(l<adj)&(labels[:,None]==labels[adj])
 g=csr_matrix((np.ones(same.sum(),'b'),(l[same],adj[same])),shape=(len(adj),len(adj)))
 k,r=connected_components(g,directed=False)
 return r,np.bincount(r)
def histogram(c,n=10,div=12):
 t=(c.astype('i')//div)@[65536,256,1]
 bins=np.bincount(t)
 top=np.argsort(-bins)[:n]
 return [(str((np.array([k//65536,k//256%256,k%256])*div+div//2).tolist()),int(bins[k])) for k in top if bins[k]>0]
def info(rgb,p,norm,metal):
 x,y,z=p.T;Y=abs(y);nx,ny,nz=norm.T
 parts={'all':z>0,'arm':(Y>120)&(z>570),'neck':z>916,'under':(z>518)&(z<600)&(Y<95)&(nz<-.55),'belt':(x>73)&(Y<75)&(z>650)&(z<715),'hem':(z>510)&(z<595)&(Y<95),'skirt':(z>580)&(z<650)&(Y<82),'tip':(z<400)&(Y>112),'back':(z<630)&(x<-36)&(nx>0.6)}
 for k,sel in parts.items():
  print(k,int(sel.sum()),'metal',np.sum((metal>160)&sel),histogram(rgb[sel],9))
 print('by elevation')
 for lo,hi in zip([0,150,270,400,525,540,550,570,625,660,680,695,705,740,770,820,900,950],[150,270,400,525,540,550,570,625,660,680,695,705,740,770,820,900,950,1000]):
  ix=(z>=lo)&(z<hi)
  if ix.any():print(lo,hi,'n',ix.sum(),'X',p[ix,0].min(),p[ix,0].max(),'Y',p[ix,1].min(),p[ix,1].max(),histogram(rgb[ix],5))
if __name__=='__main__':
 ids,v,f,p,norm,rgb,rough,metal,area=read()
 x,y,z=p.T;Y=abs(y);nx,ny,nz=norm.T
 info(rgb,p,norm,metal)
 adj,dead=graph(v,f)
 print('degenerate',dead.sum(),'boundary',(adj==np.arange(len(f))[:,None]).sum())
 comp,count=components(adj,np.zeros(len(f),'b'))
 for i in np.argsort(-count)[:10]:
  t=comp==i
  print(i,count[i],np.around(p[t].min(0),2),np.around(p[t].max(0),2),histogram(rgb[t],3))

