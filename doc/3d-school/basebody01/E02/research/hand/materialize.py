from solve import *
from create import write
V,f,u,cut=raw()
v,t,q,c,e,counts=charts(cc(),V,f,u)
fixed=np.load(here/'candidate1.9.npy')
assert fixed.shape==q.shape and fixed.min()>0 and fixed.max()<UNIT
norm=fixed.astype('f4')/np.float32(UNIT)
R=norm[t]
L=R[:,[0,2,1]].copy()
L[:,:,0]=np.float32(1)-L[:,:,0]
write('v2_R',R);write('v2_L',L)
print('v2 files written',R.shape,L.shape,flush=True)
