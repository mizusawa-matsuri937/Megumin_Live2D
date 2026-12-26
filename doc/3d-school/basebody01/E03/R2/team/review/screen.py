"""Measure the non-skin gap between jaw and throat on a matched R45 optical sample."""
from pathlib import Path
import json,hashlib,sys
import numpy as np
from PIL import Image
P=Path(__file__).resolve().parent
def measure(file,threshold):
 a=np.asarray(Image.open(file).convert('RGB')).astype(float)
 assert a.shape==(760,760,3)
 # Observe the known small region of blue-gray backdrop between the red skin and the hair.
 y=np.arange(317,388)
 blank=(a[y,407:468,0]-a[y,407:468,2])<threshold
 ok=blank.sum(1)>1;blank=blank[ok];y=y[ok]
 neck=np.argmax(blank,axis=1)+407
 jaw=467-np.argmax(blank[:,::-1],axis=1)
 jx=np.flatnonzero(blank.any(0));jy=y[np.argmax(blank[:,jx],axis=0)]
 jx+=407;mask=jx>=neck[0];jx=jx[mask];jy=jy[mask]
 def angle(i):
  change,off=np.polyfit(y[:i],neck[:i],deg=1)
  slope,bias=np.polyfit(jx[:i],jy[:i],deg=1)
  # angle change from the ascending neck tangent to the chin, screen y downward.
  diff=np.degrees(np.arctan(slope)-np.arctan2(-1,-change))
  return float(diff)
 return dict(first_gap_xy=[int(neck[0]),int(y[0])],samples=[[int(yy),int(n),int(j)]for yy,n,j in zip(y,neck,jaw)],projected_turn_deg={str(i):angle(i)for i in (6,10,14,20)})
def main():
 files=sys.argv[1:] or ['arc','fairG']
 d=dict(scope='Matched R45 760px Cycles previews. Least-squares tangent fits of 6/10/14/20-pixel spans at backdrop corner. Threshold R - B below 0/5/10 distinguishes the blue-gray backdrop. Pixel metric is view-dependent and not a face angle.',rows={})
 for k in files:
  p=P.parents[1]/'work'/f'{k}_5_r45.png'
  d['rows'][k]=dict(sha256=hashlib.sha256(p.read_bytes()).hexdigest(),test={str(t):measure(p,t) for t in (0,5,10)})
  print(k,[(z['first_gap_xy'],{u:round(v,1) for u,v in z['projected_turn_deg'].items()})for z in d['rows'][k]['test'].values()])
 (P/'screen.json').write_text(json.dumps(d,indent=1)+'\n')
if __name__=='__main__':main()
