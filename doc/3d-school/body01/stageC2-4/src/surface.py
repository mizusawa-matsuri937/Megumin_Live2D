"""Signed distance to the accepted H02-S surface, coordinates X dorsal, Y thumb, Z wrist."""
from pathlib import Path
import numpy as np,os,sys,hashlib
from scipy import ndimage as nd
from scipy.spatial import cKDTree
D=Path(__file__).resolve().parents[1]
tmp=Path(os.environ['C24_TMP'])
sys.path.insert(0,str(D.parent/'stageC2-3b'/'src'))
from shape import gl,sha
hand=D.parent/'stageC2-3b/model/H02-S.glb'
assert sha(hand)=='22eb46617dcd7c7d02cda3c0ccd936c624d0f082215892bedeec1b92ce5835e5'
h=.00117
origin=np.array([-.1120432,-.1840261,.15170343])
sz=(194,318,454)
path=tmp/'distance.npy'
def grid():
 if path.exists():return np.load(path,mmap_mode='r')
 j,b,a=gl(hand)
 p=((a(0)+np.asarray(j['nodes'][0]['translation']))[:,[0,2,1]]*[1,-1,1])
 n=a(1)[:,[0,2,1]]*[1,-1,1]
 # A cloud dilated by a thin band suffices. Evaluate true sub-pixel distances
 # with nearest surface samples, oriented by H02-S unit normals.
 mask=(p[:,2]>origin[2]-.004)&(p[:,2]<origin[2]+h*sz[2]+.004)
 p=np.ascontiguousarray(p[mask]);n=np.ascontiguousarray(n[mask])
 seeds=np.rint((p-origin)/h).astype(int)
 hit=np.zeros(sz,bool);seeds=seeds[((seeds>=0)&(seeds<sz)).all(1)]
 hit[tuple(seeds.T)]=True
 dist=nd.distance_transform_edt(~hit).astype(np.float32)
 keep=dist<13
 idx=np.column_stack(np.nonzero(keep)).astype('i')
 print('Distance samples',len(idx),flush=True)
 tree=cKDTree(p,leafsize=25,balanced_tree=False)
 for i in range(0,len(idx),180000):
  q=idx[i:i+180000]
  plane=origin+q*h
  dd,ii=tree.query(plane,workers=6)
  signed=np.einsum('ij,ij->i',plane-p[ii],n[ii])
  # Near zero use normal distance, farther away use Euclidean distance.
  blend=np.clip((dd-.0009)/.002,0,1)
  dist[tuple(q.T)]=((1-blend)*signed+blend*np.copysign(dd,signed))/h
 # The deep interior is excluded using a flood separated by the sample band.
 interior=nd.binary_fill_holes(dist[:,:,0]<.0)
 for iz in range(sz[2]):
  sl=dist[:,:,iz]
  sl[(sl>12.9)&nd.binary_fill_holes(sl<.0)]=-14
 dist=np.clip(dist,-11,11)
 # Smooth away residual triangle discretisation without moving skin.
 dist=nd.gaussian_filter(dist,.87,mode='nearest')*h
 np.save(path,dist)
 return dist
if __name__=='__main__':grid()
