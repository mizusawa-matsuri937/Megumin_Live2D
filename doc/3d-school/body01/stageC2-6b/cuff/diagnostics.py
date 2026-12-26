"""Local first-hit previews of coat-to-lining boundaries. No light, no hands. Never modifies source images."""
from cuff import *
import subprocess,tempfile,ctypes as ct
from PIL import Image
cams=json.loads((D.parents[1]/'stageC2-6/records/cameras.json').read_text())
with tempfile.TemporaryDirectory(dir=D) as w:
 path=w+'/raster.dylib'
 subprocess.run(['clang++','-std=c++17','-dynamiclib','-O3','-fPIC',str(D/'raster.cpp'),'-o',path],check=True)
 lib=ct.CDLL(path)
 lib.raster.argtypes=[ct.c_int]*3+[ct.c_void_p]*4
 lib.raster.restype=None
patch=np.load(D/'patch.npz')
def raw(mat,weights):return np.where((mat==34)[:,None],weights,(mat==4)[:,None].astype('d'))
def render(name,x0=0,y0=0,w=1248,h=1248,scale=1,aa=2):
 cam=cams[name];sgn=1 if name.endswith('L') else -1
 selected=(v[:,1]*sgn>115)&(v[:,2]>545)&(v[:,2]<704)
 ids=np.flatnonzero(selected[f[:,0]])
 ids=ids[np.isin(m[ids],[3,4,34])]
 V,F=weld(ids)
 current=m[ids]; weights=mix[ids]
 before=raw(current,weights)
 a,b,c=np.intersect1d(ids,patch['ids'],return_indices=True)
 current[b]=patch['mat'][c]; weights[b]=patch['mix'][c]
 after=raw(current,weights)
 src=np.ascontiguousarray(np.stack((before,after),axis=1))
 forward=unit(np.subtract(cam['position'],cam['target']))
 right=unit(np.cross([0.,0.,1.],forward));up=np.cross(forward,right)
 pts=(V-np.multiply(cam['target'],1000))@np.asarray([right,-up,forward]).T
 pts[:,:2]=(pts[:,:2]*(1248/(cam['ortho']*1000))+[624-x0,624-y0])*scale*aa-.5
 pts=np.ascontiguousarray(pts); F=np.ascontiguousarray(F)
 ww=w*scale;hh=h*scale
 out=np.full((hh*aa,ww*aa,2),-1.,'f')
 lib.raster(ww*aa,hh*aa,len(F),*(q.ctypes.data for q in (pts,F,src,out)))
 inside=out>=0
 mask=inside.reshape(hh,aa,ww,aa,2).mean((1,3))
 dye=np.maximum(out,0).reshape(hh,aa,ww,aa,2).mean((1,3))
 rgb=(1-mask[...,None])*np.array([234,238,245])+mask[...,None]*np.array([55,52,58])+dye[...,None]*np.array([105,0,9])
 return np.around(rgb).astype('B')
def panel(cuts,scale):
 sections=[]
 for k,x,y,w,h in cuts:
  q=render(k,x,y,w,h,scale=scale,aa=3)
  h,w=q.shape[:2]
  sections.append(np.hstack([q[:,:,0],np.full((h,10,3),245,'B'),q[:,:,1]]))
  sections.append(np.full((10,w*2+10,3),245,'B'))
 return Image.fromarray(np.vstack(sections[:-1]))
if __name__=='__main__':
 import sys
 if '--scout' in sys.argv:
  a=[render(k,aa=1) for k in ('cuffL','cuffR','palmL','handR')]
  Image.fromarray(np.vstack([np.hstack([x[:,:,0],x[:,:,1]]) for x in a])).resize((640,1280)).save(D/'scout.png')
 else:
  panel([('cuffL',776,503,320,164),('cuffL',376,910,320,164),('cuffR',688,420,320,164),('palmL',403,25,320,164),('handR',328,0,320,164)],2).save(D/'seams.png')
