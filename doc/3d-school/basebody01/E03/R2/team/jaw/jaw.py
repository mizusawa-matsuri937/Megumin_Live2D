from probe import *
from scipy.ndimage import gaussian_filter,distance_transform_edt,map_coordinates
path=Path(__file__).resolve().parent
def ease(x,a,b):
 t=np.clip((x-a)/(b-a),0,1);return t*t*(3-2*t)
def cylindrical(v):
 x,y,z=v.T; x=x-.043
 return np.hypot(x,y)*1000,np.rad2deg(np.arctan2(y,x)),z*1000
def surface():
 r,a,z=cylindrical(hv)
 r=np.rint(4*r).astype(int);a=np.rint(a+105).astype(int)
 keep=(r>16)&(r<184)&(a>=0)&(a<=210)&(z>945)&(z<998)
 grid=np.full((211,184),np.inf)
 np.minimum.at(grid,(a[keep],r[keep]),z[keep])
 missing=~np.isfinite(grid)
 grid=grid[tuple(distance_transform_edt(missing,return_distances=False,return_indices=True))]
 sm=gaussian_filter(grid,(1.4,2.15))
 def lookup(r,a):return map_coordinates(sm,[a+105,r*4],order=3,mode='nearest')
 return lookup
H=surface()
def morph(v=sv,width=1.,sharp=.94,start=61,end=84,front=0,span=0,lead=0):
 out=v.copy();rr,aa,zz=cylindrical(v)
 ix=np.flatnonzero((zz>944)&(zz<990)&(np.abs(aa)<end)&(rr>11))
 r,a,z=rr[ix],aa[ix],zz[ix]
 B=H(r,a)
 d=z-B
 # Extend the throat tangentially to the actual chin. The map is a pair of
 # shears in jaw-relative polar coordinates, followed by a monotone easing
 # of the signed separation. Fade inside the hidden upper cavity.
 b=width*ease(np.abs(a),end,start)*ease(r,12,19)*ease(z,944,949)*ease(z,983,972)
 scale=ease(abs(a),75.,24.)
 k=2.28+lead*scale
 c=sharp*k
 h=d-c*(1+np.tanh((d-c)/k))
 increase=(6.3+front*scale)*.5*(1+np.tanh((d-c)/(4.3+span*scale)))
 t=ease(d,14,6)*b
 rt=r+increase*t
 zt=H(rt,a)+d+(h-d)*t
 alpha=np.deg2rad(a)
 out[ix]=np.stack([43+rt*np.cos(alpha),rt*np.sin(alpha),zt],axis=1)*.001
 return out
def export(tag='jaw',**kwargs):
 V=morph(**kwargs).astype('f')
 u=np.flatnonzero((V!=sv.astype('f')).any(1))
 np.savez(path/(tag+'.npz'),ids=sid[u],old=sv[u].astype('f'),new=V[u],delta=V[u]-sv[u].astype('f'))
 print('moved',len(u),'peak',np.linalg.norm(V[u]-sv[u],axis=1).max(),V[u,2].min(),V[u,2].max())
 fs=sf[np.isin(sf,u).any(1)]
 def normals(v):
  a,b,c=v[fs].transpose(1,0,2)
  n=np.cross(b-a,c-a);S=np.linalg.norm(n,axis=1)
  return n/S[:,None],S
 A,aa=normals(sv);B,bb=normals(V)
 print('normal max',np.rad2deg(np.arccos(np.clip((A*B).sum(1),-1,1))).max(), 'area ratio', (bb/aa).min(),(bb/aa).max())
 for a in [0,20,40,60,70,75,80]:
  x=section(V,sf,np.radians(a))
  x=x[(x[:,0]>18)&(x[:,1]>949)]
  d=x[:,1]-H(x[:,0],np.full(len(x),a))
  print(a,x[np.argsort(abs(d))[:6]].round(3).tolist())
 return V
if __name__=='__main__':export()
