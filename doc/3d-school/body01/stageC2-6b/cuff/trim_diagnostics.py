from diagnostics import *
patch=np.load(D/'trim.npz')
def show(name,x0,y0,w,h,scale,aa,lo,hi,slot):
 cam=cams[name]
 selected=(v[:,2]>455)&(v[:,2]<595)&(abs(v[:,1])<137)
 ids=np.flatnonzero(selected[f[:,0]])
 V,F=weld(ids)
 current=m[ids]; weights=mix[ids]
 def colour(amt,c):
  return np.where((amt==slot)[:,None],c,(amt==hi)[:,None].astype('d'))
 before=colour(current,weights)
 a,b,c=np.intersect1d(ids,patch['ids'],return_indices=True)
 current[b]=patch['mat'][c]; weights[b]=patch['mix'][c]
 after=colour(current,weights)
 src=np.ascontiguousarray(np.stack((before,after),axis=1))
 forward=unit(np.subtract(cam['position'],cam['target']))
 right=unit(np.cross([0.,0.,1.],forward));up=np.cross(forward,right)
 pts=(V-np.multiply(cam['target'],1000))@np.asarray([right,-up,forward]).T
 pts[:,:2]=(pts[:,:2]*(1248/(cam['ortho']*1000))+[624-x0,624-y0])*scale*aa-.5
 pts=np.ascontiguousarray(pts); F=np.ascontiguousarray(F)
 ww=w*scale;hh=h*scale
 out=np.full((hh*aa,ww*aa,2),-1.,'f')
 lib.raster(ww*aa,hh*aa,len(F),*(q.ctypes.data for q in (pts,F,src,out)))
 mask=(out>=0).reshape(hh,aa,ww,aa,2).mean((1,3))
 dye=np.maximum(out,0).reshape(hh,aa,ww,aa,2).mean((1,3))
 rgb=(1-mask[...,None])*np.array([234,238,245])+mask[...,None]*np.array([255,211,195])+dye[...,None]*np.array([-160,-133,-122])
 q=np.around(rgb).astype('B')
 return np.vstack([q[:,:,0],q[:,:,1]])
a=show('waist',240,895,766,122,2,2,0,2,24)
b=show('knees',681,133,383,92,4,2,7,8,37)
Image.fromarray(np.vstack([a,b])).save('trim_preview.png')
