"""Measure the outside envelope of a view as horizontal intervals for a contour diagram."""
from measure import *
from silhouettes import origins
direction='front' if '--palm' in sys.argv else 'left'
for key,filename in [('H01','v01'),('H02','v02')]:
 file=D/key/direction/('v03.png' if direction=='front' else filename+'.png')
 data=maskof(imgload(file));t,h,c=origins(data)
 rows=[]
 for j in range(t,t+h):
  parts=ranges(data[j],2)
  if not parts: continue
  for i,k in parts:
   rows.append((j,1023-k,1023-i))
 name=key+'_palm' if direction=='front' else key
 print(json.dumps(dict(group=name,source=str(file.relative_to(D)),rows=rows),separators=(',',':')))

