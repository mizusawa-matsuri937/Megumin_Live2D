"""Sample actual previous fabric at each intact boundary. Distances from surfaces, never from a camera."""
from pathlib import Path
import sys,io,numpy as np
from scipy.spatial import cKDTree
from scipy.ndimage import map_coordinates
from PIL import Image
D=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(D.parent/'stageC2-3b/src'))
from shape import gl
cut=np.load(D/'fit/cut.npz')
j,b,at=gl(D.parent/'stageC/compatible/C01_blender.glb')
def texture(k):
 w=j['bufferViews'][j['images'][j['textures'][k]['source']]['bufferView']]
 o=w.get('byteOffset',0)
 return np.array(Image.open(io.BytesIO(b[o:o+w['byteLength']])))[:,:,:3]
colour=texture(1);mr=texture(2)
def srgb(u):return np.where(u<=.04045,u/12.92,((u+.055)/1.055)**2.4)
def picked(k):
 u=at(2)[cut[k+'_indices']][:,::-1]*4096-.5
 def sample(c):
  return map_coordinates(c,u.T,mode='grid-wrap',order=1,output='d')/255.
 return np.c_[srgb(np.stack([sample(c) for c in colour.transpose(2,0,1)],-1)),sample(mr[:,:,1]),sample(mr[:,:,2])]
def ease(v):
 v=np.clip(v,0,1)
 return v*v*(3-2*v)
names=['torso','R','L','neck']
samples={k:picked(k) for k in names}
def attribute(data):
 p=data['verts'].astype('d')
 f=data['faces']
 result=np.zeros((len(p),6),'f')
 x,y,z=p.T
 for k,select,fall in [('torso',z<=.746,.037),('R',(y<-.083)&(z<.809),.035),('L',(y>.083)&(z<.809),.035),('neck',z>.937,.014)]:
  ids=np.where(select)[0]
  if not len(ids):continue
  pos=cut[k];c=samples[k]
  dist,i=cKDTree(pos).query(p[ids],k=14)
  # The nearby placket belongs to a different dye. Smoothing across that boundary produces a fringe.
  spread=np.minimum(.0042,.00022+.25*dist[:,0])
  w=np.exp(-(dist**2-dist[:,0:1]**2)/spread[:,None]**2)
  if k=='torso':
   light=(cut['torso_rgb'][:,0]>130)
   la=(x[ids]>.057)&(abs(y[ids])<(.035-.16*(z[ids]-.704)))
   mask=light[i]==np.where(dist[:,0]<.001,light[i[:,0]],la)[:,None]
   w*=np.where(mask,1.,.00001)
  w/=w.sum(1,keepdims=True)
  alpha=1-ease((dist[:,0]-.0003)/fall)
  tgt=alpha>result[ids,5]
  val=np.einsum('ij,ijk->ik',w,c[i])
  result[ids[tgt],:5]=val[tgt];result[ids[tgt],5]=alpha[tgt]
 return result
result={k:attribute(np.load(D/n)) for k,n in [('core','records/core.npz'),('bridge','fit/bridge.npz')]}
np.savez_compressed(D/'records/join.npz',**result)
for k,d in result.items():print(k,len(d),np.sum(d[:,-1]>0),np.sum(d[:,-1]==1),d.max(0))
