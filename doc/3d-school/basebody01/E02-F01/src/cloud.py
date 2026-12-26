from import_glb import header,dest
import numpy as np
def raw():
 m,base=header(dest)
 def extract(i):
  a=m['accessors'][i];buf=m['bufferViews'][a['bufferView']];offset=base+buf.get('byteOffset',0)+a.get('byteOffset',0)
  return np.memmap(dest,dtype='<f4'if i<2 else '<i4',mode='r',offset=offset,shape=(a['count'] if i<2 else a['count']//3,3))
 return extract(0),extract(2)
if __name__=='__main__':
 v,f=raw();print(v.min(0),v.max(0),f.max())
 for h in [0,.025,.04,.06,.09,.13,.2,.25,.4,.6,.9,.99]:
  p=v[abs(v[:,1]-h)<.004]
  print(h,len(p),p.mean(0).round(3),p.min(0).round(3),p.max(0).round(3))
 for x in [-.26,.24,.27,.28,.285,.29,.295]:
  y=v[(abs(v[:,2]-x)<.001)&(v[:,1]<.12)]
  if len(y):print(x,len(y),y.min(0).round(4),y.max(0).round(4))
def align():
 v,f=raw()
 return np.ascontiguousarray(v[:,[2,0,1]]*190.0+[47,0,0],dtype='f'),np.asarray(f)
