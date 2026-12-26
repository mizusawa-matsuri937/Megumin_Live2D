"""Uniform waist assembly in 1/1000 Blender units. No project file mutations."""
from pathlib import Path
import sys,os,json,numpy as np
from scipy.interpolate import CubicSpline, PchipInterpolator
D=Path(__file__).resolve().parents[1];W=Path(os.environ['C25B_TMP']);dest=D/'belt'
ta=2*np.pi
catalog={'strap':['弧形腰带 · 带孔',['belt','belt_edge','belt_hole']],
 'tab':['皮带内折衬',['belt_edge','belt_hole']],
 'frame':['银扣 · 外框',['buckle','buckle_dark']],
 'pin':['银扣 · 扣针',['buckle','buckle_dark']]}
def mesh(name,V,F,Z,U):
 V=np.asarray(V,'f')*.001;F=np.asarray(F,'i');Z=np.asarray(Z,'u1');U=np.asarray(U,'f')
 a,b,c=V.astype('d')[F.T]
 norm=np.cross(b-a,c-a)
 vol=np.einsum('ij,ij->',a,norm)/6
 if vol<0:F=F[:,::-1].copy();U=U[:,::-1].copy()
 assert len(Z)==len(F) and len(U)==len(F) and np.min(np.linalg.norm(norm,axis=1))>1e-14
 np.savez_compressed(dest/(name+'.npz'),verts=V,faces=F,uv=U,zone=Z)
 print(name,len(F),'vol',round(abs(vol)*1.e9,2),'range',(1000*V.min(0)).round(3),(1000*V.max(0)).round(3),flush=True)
def band(name,rings,zones):
 # Closed annulus. UV cut on the inside of both cycles.
 v=np.array(rings);n,m,_=v.shape
 ids=np.arange(n*m).reshape(n,m);i=ids.ravel();j=np.roll(ids,-1,1).ravel()
 t=np.vstack([np.c_[i,j,(j+m)%(m*n)],np.c_[i,(j+m)%(m*n),(i+m)%(m*n)]])
 zone=np.tile(np.repeat(np.asarray(zones),m),2)
 def arc(a,d):
  dl=np.linalg.norm(a-np.roll(a,-1,axis=d),axis=-1).mean(axis=1-d)
  s=np.r_[0,np.cumsum(dl)]
  return .01+.98*s/s[-1]
 u=arc(v,1);p=arc(v,0)
 uv=np.stack(np.meshgrid(u,p),axis=-1).reshape(-1,2)
 ix=np.arange((m+1)*(n+1)).reshape(n+1,m+1)[:-1,:-1].ravel()
 faces=np.vstack([np.c_[ix,ix+1,ix+m+2],np.c_[ix,ix+m+2,ix+m+1]])
 mesh(name,v.reshape(-1,3),t,zone,uv[faces])
def ease(v):
 v=np.clip(v,0.,1.)
 return v*v*(3-2*v)
def base(y,z):
 return 80.5-.00235*y*y
def level(y):
 u=abs(y)
 q=np.clip(u-28.,0.,6.)
 curve=np.minimum(u,28.)+q-q*q/12.
 return 682.47-.012*y-.00166*curve*curve
def position(y,h,d):
 z=level(y)+h
 return np.stack(np.broadcast_arrays(base(y,z)+d,y,z),-1)
def rounded(w,h,r,nh=120,nv=72,nc=27):
 # CCW loop viewed from the outside. Long straight runs with tangent quarter turns.
 pts=[]
 for k in range(4):
  u=np.linspace(0,1,[nv,nh,nv,nh][k],endpoint=False)
  y=(1-2*u)*(w-r);z=(1-2*u)*(h-r)
  pts.append([np.c_[y*0+w,-z],np.c_[y,z*0+h],np.c_[-y*0-w,z],np.c_[-y,z*0-h]][k])
  a=(k+np.linspace(0,1,nc,endpoint=False))*np.pi*.5
  pts.append(np.c_[(w-r)*[1,-1,-1,1][k]+r*np.cos(a),(h-r)*[1,1,-1,-1][k]+r*np.sin(a)])
 return np.vstack(pts)
def frame():
 # Aspect / edge weights follow the uniform texture. Mild crown and eased edge reflect the studio lamps.
 contour=np.array([
 [.132,3.06],[.055,3.11],[.017,3.35],[0,3.74],[0,5.08],[.009,5.52],[.026,5.94],[.056,6.27],
 [.114,6.55],[.198,6.69],[.45,6.89],[.72,6.86],[.862,6.72],
 [.941,6.50],[.983,6.19],[1.,5.78],[1.,4.0],[.989,3.59],[.960,3.32],[.896,3.10],[.786,3.06],[.132,3.06]])
 e=np.r_[0,np.cumsum(np.linalg.norm(np.diff(contour,axis=0)*[6.25,1.],axis=1))]
 # Shape preserving interpolation avoids undershoot at the two polished walls.
 v=PchipInterpolator(e,contour)(np.linspace(0,e[-1],126,endpoint=False))
 out=[];zone=[]
 for q,d in v:
  w=30.66-10.24*q;h=17.89-5.65*q;r=1.80-.91*q
  y,z=rounded(w,h,r).T
  # Bevel-lapped corners, shallow plan curvature on the front face.
  crown=ease((d-5.38)/1.0)
  d=d+.12+.12*(1-(z/18)**2)*crown+.20*(y/30.)**2-.065*z/18.
  out.append(position(y,z,d))
  zone.append(0 if float(d.mean())>5.59 else 1)
 band('frame',out,zone)
CY=-8.94;CH=.80
def edges(y,h):
 # Sides enter the two front facings at different angles.
 zz=level(y)+h
 left=-(48.6-.286*(zz-682.))
 right=46.1-.250*(zz-682.)
 return left,right
def strap():
 # The perforation is part of the manifold. Corresponding loops run from the round punched
 # edge to each point on the outer outline, around the rolled edge and back to the inner wall.
 y,h=rounded(43.5,13.,.72,nh=209,nv=81,nc=15).T
 l,r=edges(y,h)
 y=l+(r-l)*(y+43.5)/87.
 a=np.arctan2((h-CH)/1.58,(y-CY)/1.76)
 outer=np.c_[y,h];inner=np.c_[CY+1.76*np.cos(a),CH+1.58*np.sin(a)]
 dist=np.linalg.norm(outer-inner,axis=1)
 v=[];z=[]
 def add(p,d,zone):
  v.append(position(*p.T,d));z.append(zone)
 def loop(t):return inner+(outer-inner)*np.broadcast_to(t,(len(dist),))[:,None]
 front=2.55;back=.80
 for theta in np.linspace(0,np.pi/2,11,endpoint=False):
  p=loop(.215*(1-np.cos(theta))/dist)
  add(p,front-.215*(1-np.sin(theta)),2 if theta<.65 else 0)
 for t in np.linspace(0,1,178,endpoint=False):
  p=loop(.215/dist+(1-.535/dist)*t)
  y0,h0=p.T
  # Fine edge depression in the actual leather, no stitch graphic.
  rel=.078*(1-(h0/13.)**2)-.052*np.exp(-((abs(h0)-11.74)/.27)**2)
  rel-=.080*np.exp(-((abs(y0)-21.0)/5.5)**2)*np.exp(-((abs(h0)-11.8)/1.5)**2)
  add(p,front+rel*ease((1.-t)*dist/1.42)*ease((t*dist)/1.15),0)
 for th in np.linspace(0,np.pi/2,15,endpoint=False):
  add(loop(1-.32*(1-np.sin(th))/dist),front-.32*(1-np.cos(th)),0 if th<1.14 else 1)
 for d in np.linspace(front-.32,back+.24,8,endpoint=False):add(outer,d,1)
 for th in np.linspace(0,np.pi/2,12,endpoint=False):add(loop(1-.24*(1-np.cos(th))/dist),back+.24*(1-np.sin(th)),1)
 for t in np.linspace(0.,1.,93,endpoint=False):add(loop(1-.24/dist-(1-.42/dist)*t),back,1)
 for th in np.linspace(0,np.pi/2,10,endpoint=False):add(loop(.18*(1-np.sin(th))/dist),back+.18*(1-np.cos(th)),2)
 for d in np.linspace(back+.18,front-.215,10,endpoint=False):add(inner,d,2)
 band('strap',v,z)
def tab():
 # Short dark underside of the folded leather, visible only through the punched aperture.
 y=np.linspace(-1,1,171)[:,None];h=np.linspace(-1,1,101)[None,:]
 p=position(-9.40+y*(14.40-.94*h**8),h*(10.75-.81*y**8),.623)
 q=p.copy();q[:,:,0]-=.32
 slab('tab',p,q)
def slab(name,front,rear):
 n,m,_=front.shape;N=n*m
 k=np.arange(N).reshape(n,m);i=k[:-1,:-1].ravel()
 f=np.vstack([np.c_[i,i+m,i+m+1],np.c_[i,i+m+1,i+1]])
 a=np.r_[k[:-1,0],k[-1,:-1],k[:0:-1,-1],k[0,:0:-1]];b=np.roll(a,-1)
 t=np.vstack((f,f[:,::-1]+N,np.c_[a,b+N,b],np.c_[a,a+N,b+N]))
 v=np.r_[front.reshape(-1,3),rear.reshape(-1,3)]
 uv=np.c_[k.ravel()//m/(n-1),k.ravel()%m/(m-1)]
 s=np.linspace(.01,.99,len(a)+1);u0=np.c_[s,s*0+.01];u1=u0+[0,.045]
 u=np.concatenate([uv[f]*[.46,.88]+[.02,.09],uv[f[:,::-1]]*[-.46,.88]+[.98,.09],np.stack([u0[:-1],u1[1:],u0[1:]],1),np.stack([u0[:-1],u1[:-1],u1[1:]],1)])
 mesh(name,v,t,np.r_[np.ones(len(f)),np.zeros(len(t)-len(f))],u)
if __name__=='__main__':
 frame();strap();tab()
 (dest/'parts.json').write_text(json.dumps(catalog,ensure_ascii=False,indent=2))
