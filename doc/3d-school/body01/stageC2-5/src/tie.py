"""Striped school tie. Colour boundaries cut through the cloth grid as continuous diagonals."""
from wrap import *
def stripes(name):
 d=np.load(out/(name+'.npz'))
 v=d['verts'].astype(float)*1000;f=d['faces'];uv=d['uv']
 x,y,z=v.T
 if name=='blade':
  # Along the axis from under the knot. Longitudinal fractions measured on the atlas.
  t=900.7-z
  ds=[]
  for start,end,slope in [(.049,.095,.59),(.170,.230,.61),(.305,.373,.66),(.459,.551,.67),(.659,.746,.75),(.886,1.4,.82)]:
   dist=t+slope*y+.5*np.tanh(y/6)*np.sin(z/30)
   ds.append(np.minimum(dist-start*190,end*190-dist))
  field=np.max(ds,axis=0)
 else:
  t=924.35-z+.425*y-.016*y*y
  field=np.minimum(t-7.0,17.4-t)
 # Interpolate signed dye coordinates. Split every triangle crossing a stripe; no duplicate covering faces.
 mask=field[f]>0;take=mask.all(1)|(~mask).all(1)
 extra=[];ff=[];uu=[];zz=[];edges={}
 for idx in np.flatnonzero(~take):
  s=mask[idx];a=1 if s.sum()==1 else 0
  j=np.flatnonzero(s==a)[0];ids=np.roll(f[idx],-j);w=np.roll(uv[idx],-j,axis=0)
  def point(k):
   i,h=map(int,ids[[0,k]])
   key=(min(i,h),max(i,h))
   t=np.clip(field[i]/(field[i]-field[h]),.036,.964)
   if key not in edges:
    edges[key]=len(v)+len(extra);extra.append(v[i]+(v[h]-v[i])*t)
   return edges[key],w[0]+(w[k]-w[0])*t
  m,mu=point(1);n,nu=point(2)
  ff.extend([[ids[0],m,n],[m,ids[1],ids[2]],[m,ids[2],n]])
  uu.extend([[w[0],mu,nu],[mu,w[1],w[2]],[mu,w[2],nu]])
  zz.extend([a,1-a,1-a])
 save(name,np.vstack([v,extra]),np.vstack([f[take],ff]),np.r_[mask[take,0],zz],np.concatenate([uv[take],uu]))
def tie():
 u=np.linspace(-1,1,121)[:,None];t=np.linspace(0,1,477)[None,:]
 end=710.9+18.95*np.abs(u)
 z=(1-t)*900.65+t*end+3.25*G(t,.053)
 width=P([710,731,770,803,841,875,896,902],[18.1,18.2,16.7,14.,11.15,9.0,7.05,6.72])(z)
 y=u*width+.65*np.sin(4.8*t)*np.sin(np.pi*t)
 drape=P([710,718,731,746,762,781,798,816,829,842,855,868,882,894,901],
 [87.9,85.98,84.4,84.24,84.63,86.30,88.56,90.39,90.4,89.27,87.64,85.04,79.3,73.3,69.92])(z)
 x=drape-.86*u*u+.35*np.sin(u*3+t*4.5)*t-.96*G(t-.058,.088)*G(u,.27)+.67*G(t-.017,.12)*G(abs(u)-.61,.21)
 b=front(y,z)
 x=soft_max(x,b+1.08,1.10)
 x=ndi.gaussian_filter(x,(2.36,3.85))
 x-=(.97+.46*(1-ease(740,788,z)))*ease(710,727,z)*(1-ease(889,902,z))
 q=np.stack((x,y,z),-1)
 slab('blade',q+[1.79,0,0],q,0,0,0,steps=4,strength=.38)
 stripes('blade')
 # Rolled knot; a cushioned trapezoid with a gently pinched lower dimple.
 u=np.linspace(-1,1,125)[:,None];v=np.linspace(0,1,121)[None,:]
 z=901.04+(924.65-901.04)*v-2.08*u*u*v+.33*u*(1-v)
 w=6.64+5.06*v+1.78*np.sin(np.pi*v)
 y=w*u
 # The knot sits behind the two free collar tips.
 inner=66.85+6.88*(1-ease(.008,.45,v))+.47*u*u
 outer=75.60-3.35*u*u+1.28*np.sin(v*np.pi)-.10*G(v,.19)-1.24*G(1-v,.21)-.57*G(u,.28)*G(v,.18)
 outer=soft_max(outer,inner+1.33,.9)
 slab('knot',np.stack([outer,y,z],-1),np.stack([inner,y,z],-1),0,0,0,steps=12,strength=.45)
 stripes('knot')
if __name__=='__main__':tie()
