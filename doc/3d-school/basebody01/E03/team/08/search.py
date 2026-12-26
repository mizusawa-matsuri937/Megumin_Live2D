from trials import *

def hipmix(p,a=.54,b=.57,w=.030,s=.20,k=.0,variant='linear'):
 x,y,z=p.T
 sgn=(y>=0).astype('d')
 approach=legs._switch(y,w,s)
 radius=np.hypot(x-.031,z-.619)
 if variant=='linear':
  v=legs._blend((z-a)/(b-a),s)
 elif variant=='radius':
  v=legs._blend((.619-radius-a)/(b-a),s)
 elif variant=='coord':
  v=legs._blend(((1-k)*z+k*(.619-radius)-a)/(b-a),s)
 elif variant=='width':
  v=legs._blend((z-a)/(b-a),s)
  return legs._switch(y,.001+w*v,s)
 elif variant=='spread':
  v=legs._blend((z-a)/(b-a),s)
  return legs._switch(y,.001+w*v**k,s)
 elif variant=='exp':
  width=np.minimum(w,np.exp(k*(z-a))*.004)
  return legs._switch(y,width,s)
 return (1-v)*sgn+v*approach

def test(p,f,m=motion(90)):
 # focus upper left pelvis, crotch and inner legs
 c=p[f].mean(1)
 keep=(abs(c[:,1])<.070)&(c[:,2]>.508)&(c[:,2]<.712)
 ix,u=np.unique(f[keep],return_inverse=True)
 f=u.reshape((-1,3)).astype('i');p=p[ix]
 N,A=normals(p,f)
 E,_=edges(f)
 L=np.linalg.norm(p[E[:,1]]-p[E[:,0]],axis=1)
 H=legs._hip(p)
 def score(kw):
  l=hipmix(p,**kw)
  w=H*l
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
  mv=np.linalg.norm(v-p,axis=1)
  area=B/A
  return [sum(dot<0),dot.min(),le.min(),le.max(),area.min(),*(mv[(p[:,1]<0)&(p[:,2]<z)].max()*1000 for z in [.55,.56,.57])]
 return score

if __name__=='__main__':
 scoreB,scoreC=test(*read('legs')[:2]),test(*read('shorts_eval')[:2])
 for var in ['linear','radius','coord','width','spread','exp']:
  for w in [.025,.045,.070]:
   k0=40 if var=='exp' else .7
   for a,b in [(.55,.57),(.54,.58),(.53,.61),(.52,.62)]:
    kw=dict(variant=var,a=a,b=b,w=w,k=k0)
    q=scoreB(kw);r=scoreC(kw)
    print(var,w,a,np.round(q,2),np.round(r,2))
