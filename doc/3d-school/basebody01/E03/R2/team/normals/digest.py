import numpy as np,hashlib
def canonical(path):
 h=hashlib.sha256()
 with np.load(path) as d:
  for n,t in (('ids','<i8'),('old','<f4'),('new','<f4')):
   h.update(np.ascontiguousarray(d[n],dtype=t).tobytes())
 return h.hexdigest()
