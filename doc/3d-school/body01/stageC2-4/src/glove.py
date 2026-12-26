"""Pattern for a lined fingerless glove on H02-S. Distances in native hand coordinates."""
from surface import D,tmp,h,sz,origin,grid
import numpy as np,json,hashlib
from scipy import ndimage as nd,sparse
from skimage.measure import marching_cubes
def ease(x,a,b):
 r=np.clip((x-a)/(b-a),0,1)
 return r*r*(3-2*r)
def smax(x,y,r):
 return np.maximum(x,y)+.25*r*np.maximum(0,1-abs(x-y)/r)**2
def g(x,w):return np.exp(-(x/w)**2)
def pattern(p):
 x,y,z=p.T
 # Different planes at the five proximal phalanges. The angled thumb has its own bias.
 u=y+.007
 tip=.261-.043*ease(u,-.136,-.075)-.012*ease(u,-.074,-.022)+.020*ease(u,-.005,.065)
 tip=tip-.064*(x-.022)+.00055*np.sin(62*u+7*x)
 thumb=.341-.33*(y-.135)+.17*(x+.04)
 tip=tip+(thumb-tip)*ease(y,.086,.100)
 lower=z-tip
 # Dorsal opening continues to the wrist. The palm panel stays whole.
 v=y+.009+.03*(z-.57)
 side=abs(v)-(.044+.09*(z-.515))
 bottom=.525+.125*v
 w=smax(bottom-z,side,.014)
 w=smax(w,-x+.008,.005)
 upper=.651+.05*y+.010*np.sin(14*y+4*x)-z
 cuff=-smax(-w,-upper,.008)
 border=np.minimum(lower,cuff)
 # Thin flexible webbing, hem roll, quiet compression folds around the wrist.
 area=ease(z,.275,.412)
 web=(g(y+.112,.019)+g(y+.050,.016)+g(y-.019,.017))*ease(.32-z,.006,.05)
 web+=g(y-.092,.016)*g(z-.345,.047)
 inner=.00150+.00040*area
 outer=.00461+.00169*area-.00122*web
 outer+=.00037*np.sin(42*x+12*y+20*z)*area
 hem=(1-.63*web)*(.00125*g(border-.0034,.0038)-.00048*g(border-.010,.0023))
 outer+=hem+(.00140*g(cuff-.005,.0040)-.00045*g(cuff-.014,.0032))
 # Tailored diagonal line from thumb web towards base of palm.
 path=y-(.080-.52*(z-.355)+1.20*(z-.355)**2)
 valley=path-.002
 dart=ease(x,-.013,.032)*ease(z,.335,.38)*ease(.507-z,.003,.061)
 outer+=dart*(.00089*g(valley-.006,.0041)-.00072*g(valley,.0026))
 # Varying shallow cloth folds. Fade into the neat bound cuff and side margins.
 a=z-.578-.15*y-.007*np.sin(22*y+11*x)
 b=z-.615+.105*y+.004*np.sin(32*y+8*x)
 outer+=ease(cuff,.013,.030)*((.004*g(a,.009)-.0010*g(a+.012,.006))*g(y+.022,.102)+(.0029*g(b,.008)-.00072*g(b-.011,.006))*g(y-.024,.085))
 return inner,outer,border,dart*g(valley,.003)
dist=grid()
phi=np.full(sz,.005,dtype=np.float32)
for i in range(0,sz[2],32):
 sl=dist[:,:,i:i+32]
 ids=np.array(np.where((sl>-.0023)&(sl<.0125))).T
 d=sl[tuple(ids.T)];ids[:,2]+=i
 p=(origin+ids*h).astype('f')
 inside,outside,ed,_=pattern(p)
 phi[tuple(ids.T)]=np.minimum(.005,smax(np.maximum(d-outside,inside-d),-ed,.00155))
# Local smooth of the signed field rolls the inner and outer corners of the openings.
phi=nd.gaussian_filter(phi,.615)
edges=[float(phi.take(k,axis=i).min()) for i in range(3) for k in [0,-1]]
print('bounds at volume borders',edges,flush=True)
assert min(edges)>0
v,f,n,_=marching_cubes(phi,0,gradient_direction='ascent',allow_degenerate=False)
f=f.astype('i');v=origin+h*v.astype('d')
print('initial',len(v),len(f),flush=True)
arcs=np.concatenate((f[:,0:2],f[:,1:3],f[:,[2,0]]))
A=sparse.csr_matrix((np.ones(len(arcs)),arcs.T),shape=(len(v),)*2)
num,ids=sparse.csgraph.connected_components(A,directed=False)
counts=np.bincount(ids);print('component sizes',sorted(counts,reverse=True)[:14],flush=True)
if num>1:
 use=ids==np.argmax(counts);f=(np.cumsum(use)-1)[f[use[f[:,0]]]].astype('i');v=v[use];A=A[use][:,use]
# small nonshrinking tangential fairing of the tessellation
A=sparse.diags(1/(A@np.ones(len(v))))@A
for i in range(7):
 v+=.495*(A@v-v);v-=.404*(A@v-v)
for i in range(4):v+=.36*(A@v-v)
# Outward winding, including inside the cuffs.
def vol(v,f):return np.einsum('ij,ij->',np.cross(v[f[:,0]],v[f[:,1]]),v[f[:,2]])/6
if vol(v,f)<0:f=f[:,::-1].copy()
v=v.astype('f')
t=v[f].mean(1)
s=nd.map_coordinates(dist,((t-origin)/h).T,order=1)
a,b,e,d=pattern(t)
zone=np.where(e<.0071,2,np.where(s<(a+b)*.5,1,np.where((e<.0116)|(d>.40),3,0))).astype(np.uint8)
# Position coordinates for the subsequent repeatable, triplanar micro-fibre material.
q=nd.map_coordinates(dist,((v-origin)/h).T,order=1)
path=D/'records/glove.npz'
np.savez_compressed(path,verts=v,faces=f,zone=zone)
result=dict(vertices=len(v),triangles=len(f),signed_volume=float(vol(v,f)),chi=int(len(v)-len(f)//2),zone_counts=np.bincount(zone).tolist(),minimum_estimated_air=float(q.min()),max_offset=float(q.max()),voxel_step=h,sha256=hashlib.sha256(path.read_bytes()).hexdigest())
print(result,flush=True)
(D/'records/glove.json').write_text(json.dumps(result,indent=2)+'\n')
