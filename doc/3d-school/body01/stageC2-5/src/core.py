"""Empirical upper garment support. Measurements in milli-BU here, output in Blender BU."""
from pathlib import Path
import numpy as np, os, json
from scipy import ndimage as ndi
from scipy.interpolate import PchipInterpolator as P
from scipy import sparse
from skimage.measure import marching_cubes
D=Path(__file__).resolve().parents[1]
W=Path(os.environ['C25_TMP'])
data=dict(np.load(D/'fit/upper.npz'))
def g(x,w):return np.exp(-(x/w)**2)
def ease(x,l,h):
 r=np.clip((x-l)/(h-l),0,1)
 return r*r*(3-2*r)
def smin(a,b,k):return np.minimum(a,b)-.25*k*np.maximum(1-np.abs(a-b)/k,0)**2
def opening(z):
 return 35.-.16*(z-704)+.008*np.maximum(z-786,0)**2
def mat(p):
 x,y,z=p.T
 u=np.arctan2(y,x-33)
 level=841-23*np.sin(u)**2
 neck=933-17*np.maximum(np.cos(u),0)**4+4*np.maximum(-np.cos(u),0)**2
 return np.where(z>neck,2,np.where((z>=level)|((x>58)&(np.abs(y)<opening(z))),1,0)).astype('u1')
def fields():
 # Each column follows a radial line (0=front, 90=left shoulder). Inside
 # areas once occupied by C01 accessories use reconstructed support sections.
 A=np.arange(720)*.5;ang=np.minimum(A,360-A)
 keys=np.array([
 [710,50,52,54,63,71,74,76,73,61,55,51,48,46],
 [740,47,49,50,60,67,66,69,68,62,56,50,46,44],
 [780,50,52,57,65,71,75,78,78,73,66,59,53,50],
 [793,52,54,58,66,73,78,83,82,76,70,62,56,54],
 [805,54.4,56,60,68,76,84,90,87,81,72,65,59,57],
 [819,55.8,57,61,68,78,93,100,97,84,74,66,61,59],
 [835,55.2,56,60,67,78,98,112,101,82,72,64,60,59],
 [850,53.3,54,58,66,78,99,115,104,81,70,61,56,54],
 [862,51.5,52,55,63,74,96,111,102,78,66,59,53,51],
 [870,49,50,54,62,72,94,109,100,76,63,56,51,48],
 [880,44.8,46,50,57,69,92,105,97,73,60,53,48,45],
 [890,39.8,40.6,45,52,62,88,101,91,66,56,49,44,41.5],
 [900,35.2,36,38.7,45,55,83,96,85,65,52,45,40,38],
 [910,31.6,32,34.2,39,48,65,89,71,56,44,39,34,32],
 [917,30.3,30.7,32,35.8,42,53,71,58,47,38,33,29,27],
 [921,30.5,30.4,31,33.7,38.7,47,55,50,41,34,30,26,24],
 [925,30.7,30.3,30,31,32,35,40,37,33,30,26,23,21],
 [930,31,30.5,29,27.8,26,26,28,27,26,24,22,19,18],
 [935,31.9,31,28.8,25.5,23,22,22.5,22,21,20,18,16,15.5],
 [941,33,31.8,29,25.4,22,20.1,20,19.7,18.6,17.1,15.3,14,13.1],
 [951,34.8,33.2,29.7,25.8,22,20.3,18.6,16.9,15.1,13.6,12.3,11.4,10.9]])
 z=np.arange(710,951.01,.5)
 rows=P(keys[:,0],keys[:,1:],axis=0)(z)
 r=P(np.arange(13)*15.,rows,axis=1)(ang)
 m=data['r'][60:60+len(z)].astype(float)*1e3
 assert m.shape==r.shape
 m=ndi.gaussian_filter(m,[1.8,1.45],mode=('nearest','wrap'))
 u=ang[None,:];s=z[:,None]
 low=(1-ease(s,778,785))*(ease(u,30,43)+.20*(1-ease(u,30,43))*(1-ease(s,710,719)))
 high=ease(s,862,871)*(1-ease(s,916,924))*(ease(u,33,56)*.89)
 top=ease(s,944,951)*.85
 w=low+high+top
 r+=w*(m-r)
 r=ndi.gaussian_filter(r,[1.1,2.1],mode=('nearest','wrap'))
 return z,r
def generate():
 Z,R=fields()
 # Signed radial sections joined to the sleeve sections at the underarms.
 X=np.arange(-41.37,103.99,.52,dtype='f')
 Y=np.arange(-161.215,161.5,.52,dtype='f')
 x,y=np.meshgrid(X,Y,indexing='ij')
 radius=np.hypot(x-33,y)
 theta=(np.arctan2(y,x-33)*360/np.pi)%720
 ix=np.floor(theta).astype('i')%720
 mix=theta-ix
 arm=P([777,784,791,806,823,840,851,869],
 [[119.4,27.4,30.7,32.15],[116,27,30.45,31.85],[113,27,30.5,31.8],[108,27,30,32.3],[101,27,29.8,33],[94,28,29.8,32],[88,29,29,31],[76,29,25,24]],axis=0)(Z)
 phi=np.empty((len(X),len(Y),len(Z)),np.float32)
 ab=abs(y)
 for i,z in enumerate(Z):
  z=float(z)
  t=R[i].astype('f')
  val=radius-(t[ix]*(1-mix)+t[(ix+1)%720]*mix)
  if 777<=z<864:
   cy,cx,ra,rb=map(float,arm[i]);du=ab-cy
   ang=np.arctan2(du,x-cx)
   arm_v=(((x-cx+.070*du)/rb)**2+(du/ra)**2-1)*ra/2
   arm_v-=.70*np.sin(4*ang-.054*(z-777))*g(z-779,18)+.45*np.cos(3*ang+.017*(z-780))
   merged=smin(val,arm_v,3.5+10*ease(z,792,813))
   val=merged+ease(z,828,861)*(val-merged)
  front=ease(x,42,65)
  ed=ab-opening(z)
  # Pinched outer placket. The cloth rolls into the pink shirt below the tie.
  over=(2.6*ease(ed,-.2,3.3)+1.1*g(ed-4.5,4.2)-.8*g(ed+.4,1.5))*front*(1-ease(ab,45,64))*(1-ease(z,806,827))
  crease=(1.15*g(ed-11,2.8)-.52*g(ed-15,3))*g(z-770,38)*front
  # Two different broad tension folds, lightly gathered along the belt seam.
  belt=(.91*np.cos(.28*y-.15*z)+.48*np.sin(.39*y+.24*z))*g(z-710,11)*front*(1-ease(ab,18,38))
  shoulder=(1.12*g(ab-(72-.57*(z-870)),2.8)-1.0*g(ab-(68-.57*(z-870)),4.4))*g(z-885,16)*front
  shoulder+=(-.55*g(ab-(77+.16*(z-886)),1.1)+.5*g(ab-(79+.16*(z-886)),2.8))*g(z-891,25)
  small=.60*np.sin(.13*y+.015*z)*g(z-860,49)*front
  val-=over+crease+shoulder+small+belt
  phi[:,:,i]=val
 # Before z=777 the two sleeve discs are absent. Fill that part of the
 # volume with repeated, disjoint sections so the cut has exact open edges.
 m=int(2*(777-710));yy=abs(Y)>84.
 for i in range(m):
  sub=phi[:,:,i];sub[:,yy]=phi[:,:,m][:,yy]
 phi=ndi.gaussian_filter(phi,(.78,.78,.6))
 print('grid',phi.shape,flush=True)
 v,f,_,_=marching_cubes(phi,0,spacing=(.52,.52,.5),gradient_direction='ascent',allow_degenerate=False)
 v=v.astype('d')+[X[0],Y[0],710.]
 f=f.astype('i')
 keep=~((abs(v[f,1]).mean(1)>84)&(v[f,2].min(1)<776.999))
 f=f[keep];ii,f=np.unique(f.ravel(),return_inverse=True);f=f.reshape(-1,3).astype('i');v=v[ii]
 # Fix irregular cell tessellation without shrinking shoulder volume.
 arcs=np.vstack([f[:,[0,1]],f[:,[1,2]],f[:,[2,0]]])
 a=sparse.csr_matrix((np.ones(len(arcs)),arcs.T),shape=(len(v),)*2)
 a=a.maximum(a.T)
 degree=a@np.ones(len(v));a=sparse.diags(1/degree)@a
 cuts=((v[:,2]<710.0001)|(v[:,2]>950.9999)|((abs(v[:,2]-777)<.0001)&(abs(v[:,1])>84)))
 for i in range(6):
  move=a@v-v;move[cuts,2]=0;v+=move*.40
 if np.einsum('ij,ij->',np.cross(v[f[:,0]],v[f[:,1]]),v[f[:,2]]-[33,0,820])<0:f=f[:,::-1].copy()
 zone=mat(v[f].mean(1))
 print('core',len(v),len(f),'min',v.min(0),'max',v.max(0),'zones',np.bincount(zone))
 np.savez_compressed(D/'records/core.npz',verts=(v*.001).astype('f'),faces=f,zone=zone)
if __name__=='__main__':generate()
