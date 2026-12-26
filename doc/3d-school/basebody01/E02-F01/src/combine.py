"""Build only the displaced pairs. No duplicate character or whole body data."""
import sys,hashlib
from geometry import *
from fit import toes
S=P/'team/03-surface';T=P/'team/04-toes'
def combine(label,shape,digit,amount=1.,polish=None):
 for j,k in enumerate('LR'):
  s=1-2*j;g=base[j]
  d=np.load(W/('fit'+k+'.npz'))
  a=np.load(S/(shape+'.npz'))[k]
  b=np.load(T/(digit+k+'.npz'))
  v=(d['v']+a+amount*b['delta']).astype('f')
  assert np.array_equal(v[g['v'][:,2]>.30],g['v'][g['v'][:,2]>.30])
  if polish is not None:v=polish(v,g,s,b)
  assert v[:,2].min()>.017999
  loc=local(v,s);f=g['f'];old=g['v']
  def normals(v):
   x,y,z=v[f].astype('d').transpose(1,0,2);return unit(np.cross(y-x,z-x))
  rot=np.einsum('ij,ij->i',normals(old),normals(v));print(label,k,'min dot',rot.min(),'reversed',sum(rot<0),'sole',loc[:,2].min(),'length',np.ptp(loc[loc[:,2]<37,0]))
  assert rot.min()>0
  np.savez_compressed(W/(label+k+'.npz'),v=v,nail=b['nail'],uvw=b['uvw'])
if __name__=='__main__':
 combine('arc','soft','toe',.60)
 combine('curve','strong','toe')
