"""Build continuous textile fold and boot-leather masks on the preserved surface.
Only the boot sole repair actually changes positions. All dye masks are object-space."""
import os, numpy as np
from pathlib import Path
from scipy.sparse import csr_matrix
W=Path(os.environ['C26B_TMP'])
def read(k):return np.load(W/(k+'.npy'))
def unit(v):return v/np.maximum(np.linalg.norm(v,axis=-1,keepdims=True),1e-10)
def smooth(v,lo,hi):
 s=np.clip((v-lo)/(hi-lo),0,1);return s*s*(3-2*s)
def run():
 pos=read('co')
 # Identify spatially coincident UV splits. Vertices in the Blender model stay separate.
 _,i,rev=np.unique(pos.view('V12').ravel(),return_index=True,return_inverse=True)
 v=(pos[i]+read('offset')).astype('f')
 f=rev.astype('i')[read('faces')]
 n=len(v)
 arc=f[:,[1,2,0]]
 adj=csr_matrix((np.ones(f.size,'f'),(f.ravel(),arc.ravel())),shape=(n,n));adj.data[:]=1
 adj.data/=np.repeat(np.maximum(1,np.diff(adj.indptr)),np.diff(adj.indptr))
 del arc
 def blur(src,iterations):
  for _ in range(iterations):src=.3*src+.7*(adj@src)
  return src
 normal=np.zeros_like(v)
 for t in range(0,len(f),200000):
  sl=f[t:t+200000];a,b,c=v[sl].transpose(1,0,2);area=np.cross(b-a,c-a)
  for j in range(3):np.add.at(normal,sl[:,j],area)
 normal=unit(blur(unit(normal),2))
 n2=unit(blur(normal.copy(),11))
 n3=unit(blur(n2.copy(),48))
 print('normal ranges',n,np.percentile(np.linalg.norm(n2,axis=1),[0,1,50,99]),flush=True)
 # Coarse-normal change excites a band of shadow just below a crest.
 slope=normal[:,2]-n3[:,2]
 contrast=n2-n3
 detail=slope*.84-.62*contrast[:,1]
 a,b,c=n2.T
 ao=blur(v,13)-v
 # Signed depression, scaled by the true local edge length.
 l=np.linalg.norm(v[f[:,0]]-v[f[:,1]],axis=-1)
 dx=blur(np.bincount(f[:,0],weights=l,minlength=n).astype('f')/np.maximum(1,np.diff(adj.indptr)).astype('f'),5)
 dent=np.sum(ao*n2,1)/np.maximum(dx,.00012)
 dent=blur(dent,3);detail=blur(detail,2)
 # Symmetric fill for the back of the coat, in the same studio coordinates as the key.
 form=.54*np.abs(a)-.255*b+.83*c+1.28*detail-1.08*np.maximum(dent-.036,0)
 form=np.clip(form,-1.5,1.5)
 fold=blur(smooth(dent,.055,.55),2)
 # The lining deepens inside the bell sleeves. The coat tails face the open backlight at the hem.
 x,y,z=v.T
 # Warm rolled reflection over the toe box and a long satin lobe on the boot shaft.
 toe=smooth(x,.064,.093)*smooth(z,.072,.047)
 top=smooth(c,.08,.36)
 turn=.65*smooth(a,.38,.88)+.35*top
 shell=unit(n2+normal*.18)
 side=1-np.clip(np.abs(b),0,1)
 gloss=toe*np.exp(-((shell[:,2]-.422)/.213)**2)*smooth(shell[:,0],.25,.64)*(.33+.67*smooth(b*np.sign(y),.42,-.31))
 shaft=smooth(z,.078,.122)*smooth(z,.249,.212)
 polish=(.90*np.exp(-((b+.17)/.28)**2)*smooth(a,.38,.94)+.36*np.exp(-((b-.52)/.14)**2)*smooth(a,.18,.74))*shaft
 # The front lip of the toe has a deeper lower plane. Ankle creases keep their own normals.
 ankle=smooth(z,.057,.082)*smooth(z,.116,.098)
 toe_dark=smooth(c,.38,.125)*toe
 boot=(.39*np.abs(a)-.135*b+.51*c-.40*toe_dark-.11+.25*shaft+1.15*detail*ankle-.64*np.maximum(dent-.014,0))
 boot=np.clip(boot,-1.,1.)
 shine=np.maximum(blur(gloss,2),polish*.35)
 print('fold / form',np.percentile(fold,[25,50,75,90,99]),np.percentile(form,[5,25,50,90]),flush=True)
 def save(k,field):np.save(W/(k+'.npy'),field[rev].astype('f'))
 save('form',form);save('fold',fold);save('polish',shine);save('boot',boot)
if __name__=='__main__':run()
