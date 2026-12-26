"""Render geometry-derived diagnostic projections in memory. No source pictures modified."""
from sample import np, D
import tempfile,subprocess,ctypes as ct
from PIL import Image
from functools import lru_cache
@lru_cache(maxsize=1)
def loadlib():
 with tempfile.TemporaryDirectory(dir=D) as w:
  name=w+'/project.dylib'
  subprocess.run(['clang++','-std=c++17','-O3','-fPIC','-dynamiclib',str(D/'project.cpp'),'-o',name],check=True)
  lib=ct.CDLL(name)
  lib.raster.argtypes=[ct.c_int]*4+[ct.c_float]+[ct.c_void_p]*5
  lib.raster.restype=None
 return lib
def view(v,f,az=0,el=0,o=(0,0,433),height=770,w=420,h=670,sel=None):
 lib=loadlib()
 if sel is None:sel=np.ones(len(f),np.uint8)
 else:sel=np.ascontiguousarray(sel,dtype=np.uint8)
 az,el=np.deg2rad([az,el])
 right=np.array([-np.sin(az),np.cos(az),0])
 fore=np.array([np.cos(az)*np.cos(el),np.sin(az)*np.cos(el),np.sin(el)])
 up=np.cross(fore,right)
 V=np.stack((right,up,fore));view=np.ascontiguousarray(np.c_[V,V@np.array(o)*.001],np.float32)
 hit=np.full((h,w),-1,'i')
 assert v.dtype==np.float32 and f.dtype==np.int32 and v.flags.c_contiguous and f.flags.c_contiguous
 lib.raster(w,h,len(v),len(f),1000*h/height,*(a.ctypes.data for a in (view,v,f,sel,hit)))
 return hit
def colour(hit,rgb,n=None,light=(.4,-.4,.7)):
 screen=np.full(hit.shape+(3,),[235,239,244],'B')
 ix=hit>=0
 if n is not None:
  coeff=np.clip(.72+.25*(n[hit[ix]]@np.array(light)),.48,1.)
  screen[ix]=rgb[hit[ix]]*coeff[:,None]
 else:screen[ix]=rgb[hit[ix]]
 return screen
def sheet(path,v,f,grid,colors):
 rows=[]
 for row in grid:
  cols=[]
  for item in row:
   hit=view(v,f,**item) if isinstance(item,dict) else item
   for c in colors:cols.append(colour(hit,c))
  rows.append(np.concatenate(cols,axis=1))
 Image.fromarray(np.concatenate(rows,axis=0)).save(path)

