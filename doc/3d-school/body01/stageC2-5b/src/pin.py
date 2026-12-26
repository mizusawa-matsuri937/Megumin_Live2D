"""Curved pin whose shank turns through one real punched hole."""
from hardware import *
def pin():
 # Centreline proximal cap, lever, radiused bend, tongue, tapered end.
 y0=-23.68
 row=[]
 for a in np.linspace(0.,np.pi*.5,28,endpoint=False)[1:]:
  row.append((87.36,y0-.98*np.cos(a),0.,np.sin(a),1.56,.83))
 radius=2.78; y1=CY-radius
 for u in np.linspace(0,1,160,endpoint=False):
  row.append((87.36+.23*np.sin(np.pi*u)**2-.24*ease(u),y0+(y1-y0)*u,0.,1.,1.56-.23*u,.83-.095*u))
 for a in np.linspace(0.,np.pi*.5,88,endpoint=False):
  row.append((87.12-radius*(1-np.cos(a)),y1+radius*np.sin(a),a,1.,1.33-.18*ease(a/1.58),.735+.135*ease(a/1.58)))
 for x in np.linspace(87.12-radius,82.34,62,endpoint=False):row.append((x,CY,np.pi*.5,1.,1.15,.87))
 for a in np.linspace(0.,np.pi*.5,26,endpoint=False):
  row.append((82.34-.78*np.sin(a),CY,np.pi*.5,np.cos(a),1.15,.87))
 x,y,ang,scale,width,thick=np.asarray(row).T
 # Derive the true normal in plan, with the cap normals held axially.
 ang[27:186]=np.arctan2(-np.gradient(x)[27:186],np.gradient(y)[27:186])
 L=len(row);N=94
 th=np.arange(N)*ta/N
 def soft(u):return np.copysign(abs(u)**.88,u)
 side=(thick*scale)[:,None]*soft(np.cos(th));height=(width*scale)[:,None]*soft(np.sin(th))
 yy=y[:,None]+np.sin(ang[:,None])*side
 z=level(yy)+CH+.22*ease((CY-yy)/15)+height+.72*np.sin(np.pi*np.clip((yy-y0)/(CY-y0),0.,1.))**2
 xyz=np.stack([x[:,None]+np.cos(ang[:,None])*side,yy,z],-1)
 pole0=[87.36,y0-.98,level(y0-.98)+CH+.22];pole1=[81.56,CY,level(CY)+CH]
 v=np.vstack([xyz.reshape(-1,3),pole0,pole1])
 a=np.arange(N*(L-1));b=np.where(a%N==N-1,a+1-N,a+1)
 i=np.arange(N);j=(i+1)%N
 f=np.vstack([np.c_[a,b,b+N],np.c_[a,b+N,a+N],np.c_[i+N*0,j+N*0,np.full(N,N*L)][:,::-1],np.c_[i+N*(L-1),j+N*(L-1),np.full(N,N*L+1)]])
 u=np.r_[0,np.cumsum(np.hypot(np.diff(x),np.diff(y)))]
 u=.024+.952*u/u[-1]
 def uv(k,b):return np.c_[u[a//N+k],.04+.92*((a%N+b)/N)]
 p=np.linspace(0,.92,N+1)+.04
 k=np.stack([uv(0,0),uv(0,1),uv(1,1)],1);q=np.stack([uv(0,0),uv(1,1),uv(1,0)],1)
 def cap(s,r):return np.stack([np.c_[p[:-1]*0+s,p[:-1]],np.c_[p[:-1]*0+s,p[1:]],np.c_[p[:-1]*0+r,(p[:-1]+p[1:])*.5]],1)
 tex=np.concatenate([k,q,cap(u[0],.01)[:,::-1],cap(u[-1],.99)])
 zone=np.asarray(v[f,0].mean(1)<83.58,'u1')
 mesh('pin',v,f,zone,tex)
if __name__=='__main__':pin()
