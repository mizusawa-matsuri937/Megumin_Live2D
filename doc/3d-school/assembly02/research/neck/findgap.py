from verify import *
lo=[-.010,-.035,.945]
hi=[.070,.035,1.019]
u,g,_,fi,_=part('head',lo,hi);u*=1000
hair=np.load(WORK/'head_hair.npy')[fi]>.5
ys=[0,4,8,12,14,16,18,20,22,24]
print('y','  '.join(str(y).rjust(10) for y in ys))
cuts=[cut(u,g,1,y) for y in ys]
for z in range(955,1007,1):
 print(z,end='')
 for (segments,i) in cuts:
  x,j=scan(segments,2,z)
  ah=hair[i[j]]
  print(' %5.2f/%5.2f'%(x[ah].max() if ah.any() else -1,x[~ah].min() if (~ah).any() else -1),end='')
 print()
print('ceiling')
for a in range(20,51):
 print(a,end='')
 for (segments,i) in cuts:
  z,j=scan(segments,0,a,2)
  k='H' if len(j) and hair[i[j]][0] else 'S'
  print(' %5.2f%s'%(z.min() if len(z) else -1,k),end='')
 print()
