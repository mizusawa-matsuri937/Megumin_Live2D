from common import *
def relax(lib,v,t,q,boundary,steps=7,screen=.1,margin=.35):
    lib.relax.argtypes=[i,i,i,p,p,p,p,i,d,d]
    lib.relax(len(v),len(t),len(boundary),*map(pointer,[v,t,boundary,q]),steps,screen,margin)

def shape(lib,t,q,area=.20,quality=.17,steps=150):
    lib.shape.argtypes=[i,p,p,d,d,i];lib.shape.restype=i
    return lib.shape(len(t),pointer(t),pointer(q),area,quality,steps)
UNIT=2**22
def quant(q):
    return np.rint((q*(1-8/4096)+4)*(UNIT/4096)).astype('i4')
def overlap(lib,t,q,c):
    lib.overlap.argtypes=[i,p,p,p,i,p,p];lib.overlap.restype=i
    x=np.empty((40000,3),'i');n=np.zeros(6,'i8')
    k=lib.overlap(len(t),*map(pointer,[t,q,c]),UNIT,pointer(x),pointer(n))
    return n,x[:k].copy()

