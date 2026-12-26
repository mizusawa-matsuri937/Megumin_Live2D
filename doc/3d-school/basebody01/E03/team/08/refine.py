"""Investigate whether a pelvis-supported medial transition reduces high flexion strain."""
from trials import *
def support(p,d=.50,start=.51,width=.039,k=.68,ramp=.20,inner=.0012,emd=.570):
 x,y,z=p.T
 radius=np.hypot(x-.031,z-.619)
 u=(1-k)*z+k*(.619-radius)
 saddle=legs._blend((u-.550)/(emd-.550),ramp)
 opening=legs._blend((u-start)/(.550-start),ramp)
 near=legs._switch(y,inner,ramp)
 far=legs._switch(y,width,ramp)
 hip=legs._hip(p)
 out={'pelvis':np.ones(len(p))}
 for side,a,b in [('L',near,far),('R',1-near,1-far)]:
  h=hip*((1-saddle)*a*(1-d*opening*(1-b))+saddle*b)
  out['pelvis']-=h
  shin=legs._shin(p,side)
  out['thigh.'+side]=h*(1-shin)
  out['shin.'+side]=h*shin
 out['pelvis']=np.maximum(out['pelvis'],0)
 return out

def score(p,f):
 center=p[f].mean(1)
 f=f[(abs(center[:,1])<.047)&(center[:,2]>=.49)&(center[:,2]<=.62)]
 ix,u=np.unique(f,return_inverse=True)
 f=u.reshape(-1,3);p=p[ix]
 N,A=normals(p,f)
 E,_=edges(f)
 L=np.linalg.norm(p[E[:,1]]-p[E[:,0]],axis=1)
 def calc(kw,both=False):
  W=support(p,**kw)
  w=W['thigh.L']+both*W['thigh.R']
  X,Z=p[:,0]-.031,p[:,2]-.619
  ang=2*np.arctan2(.7071067811865475*w,1-.2928932188134525*w)
  co,si=np.cos(ang),np.sin(ang)
  v=p.copy();v[:,0]=.031+co*X-si*Z;v[:,2]=.619+si*X+co*Z
  D,B=normals(v,f)
  a=ang[f].mean(1)
  c,s=np.cos(a),np.sin(a)
  U=D.copy();U[:,0]=c*D[:,0]+s*D[:,2];U[:,2]=c*D[:,2]-s*D[:,0]
  dot=np.einsum('ij,ij->i',U,N)
  le=np.linalg.norm(v[E[:,1]]-v[E[:,0]],axis=1)/L
  area=B/A
  return np.array([sum(dot<=0),dot.min(),le.min(),le.max(),area.min(),sum(le>2.5)])
 return calc
if __name__=='__main__':
 B,S=score(*read('legs')[:2]),score(*read('shorts_eval')[:2])
 for d in [0,.25,.45,.55,.68,.80,1]:
  kw=dict(d=d)
  print(d,np.round([B(kw),S(kw),B(kw,True),S(kw,True)],3))


def scan():
    from itertools import product
    B,S=score(*read('legs')[:2]),score(*read('shorts_eval')[:2])
    rows=[]
    for d,k,w,ramp,end in product([.45,.52,.58,.65],[.57,.63,.68,.73],[.034,.036,.039],[.11,.15,.19],[.570,.571]):
        kw=dict(d=d,k=k,width=w,ramp=ramp,emd=end)
        V=np.array([B(kw),S(kw),B(kw,True),S(kw,True)])
        if V[:,0].sum() or V[:,5].sum():continue
        rows.append((float(V[:,3].max()+.25/V[:,1].min()+.20/V[:,2].min()+.12/V[:,4].min()),kw,V.tolist()))
    rows.sort(key=lambda a:a[0])
    (D/'refine_sweep.json').write_text(json.dumps(rows,indent=1)+'\n')

if __name__=='__main__':scan()
