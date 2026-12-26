from analyse import *
sys.path[:0]=[str(E/'src'),str(E/'team/03')]
sys.path.remove(str(B/"E01/src"))
from poses import fk,R,skin,neck,pt
from local import dual
import json
v,f,ids=load()[1]
d=np.load(HERE.parents[1]/'records/join.npz')
b=v.copy();_,k,ii=np.intersect1d(ids,d['ids'],return_indices=True);b[k]=d['new'][ii]
g=np.load(HERE/'blend.npz');fac=np.zeros(len(b))
_,k,ii=np.intersect1d(ids,g['body_ids'],return_indices=True);fac[k]=g['body_fac'][ii]
row=json.loads((HERE.parents[1]/'records/control.json').read_text())[4]
q={k:R.from_quat(v,scalar_first=True) for k,v in row['q'].items()}
T=fk(q,np.array([0,0,-.01318257]))
X=b.copy()
for ii,ww in skin.batches(v,'body'):
 w=ww.get('head',np.zeros(len(ii)))
 Y=b[ii]+(b[ii]-pt('head'))*(row['scale']-1)*w[:,None]
 X[ii]=dual(Y,np.stack(list(ww.values()),axis=1),np.stack([T[n]for n in ww]))
N,F=normals(X,f)
screen=np.column_stack([380+X[:,1]*(760/.155),380-(X[:,2]-.94)*(760/.155)])
ss=screen[f]
for y in [364,370,376]:
 for x in range(432,443):
  keep=((ss.min(1)<[x,y])&(ss.max(1)>[x,y])).all(1)
  z=ss[keep]
  if not len(z):continue
  w=np.linalg.solve(np.concatenate([z.transpose(0,2,1),np.ones((len(z),1,3))],1),np.tile(np.array([x,y,1])[None,:,None],(len(z),1,1)))[:,:,0]
  t=f[keep]
  ok=(w>=0).all(1)
  if not ok.any():continue
  w=w[ok];t=t[ok];x0=np.sum(X[t,0]*w,1);k=np.argmax(x0);p=w[k]@b[t[k]]
  theta=np.rad2deg(np.arctan2(p[1],p[0]-.043))
  print(x,y,'depth',np.sort(x0*1000).round(2),'mask',round(w[k]@fac[t[k]],3),'n',(w[k]@N[t[k]]).round(2),'theta',round(theta,1),'p',(p*1000).round(1))
