"""Compare the exterior contour of each full-figure pair. Check source/assembled details for shifts.
This is a projection screen for missing or displaced components. See gallery.py for camera and geometry checks.
"""
import json
from pathlib import Path
import numpy as np
from PIL import Image,ImageFilter
A=Path(__file__).resolve().parents[1]
shots=json.loads((A/'records/shots.json').read_text())
def read(p):
 with Image.open(p) as im:return np.asarray(im.convert('RGB'))
def ext(p):
 rgb=read(p)
 bg=np.median(np.array([rgb[0,0],rgb[-1,-1],rgb[-1,0],rgb[0,-1]],float),axis=0)
 # On full-body frames the corner pixels sample the World camera background.
 m=np.max(abs(rgb.astype(np.int16)-bg.astype(np.int16)),axis=2)>12
 # Near-white shading changes the interior. Separately inspect the leftmost and
 # rightmost foreground runs, referenced to a large patch of the measured background.
 base=np.median(rgb[:,:25].reshape(-1,3),axis=0).astype(np.int16)
 d=np.max(abs(rgb.astype(np.int16)-base),axis=2)>2
 d[:3]=False;d[-3:]=False;d[:,:3]=False;d[:,-3:]=False
 run=d[:,:-2]&d[:,1:-1]&d[:,2:]
 left=run.argmax(1);right=rgb.shape[1]-1-run[:,::-1].argmax(1)
 left[~run.any(1)]=-1;right[~run.any(1)]=-1
 return m,np.stack([left,right],axis=0)
def dil(a):
 return np.array(Image.fromarray(a.astype('uint8')).filter(ImageFilter.MaxFilter(7))).astype(bool)
def overlap(a,b):
 a,ca=a;b,cb=b
 both=(ca>=0)&(cb>=0)
 delta=abs(ca[both]-cb[both])
 x=a & (~dil(b));y=b & (~dil(a))
 return dict(rows_missing_in_one_pass=int(np.count_nonzero((ca<0)!=(cb<0))//2),
   exterior_x_error_px_p95_p99_max=np.percentile(delta,[95,99,100]).tolist(),
   colour_outside_white=int(x.sum()),white_outside_colour=int(y.sum()),
   colour_pixels=int(a.sum()),clay_pixels=int(b.sum()),
   unmatched_ratio=float((x.sum()+y.sum())/(a.sum()+b.sum())))
def detail(p,q):
 a=read(p)
 with Image.open(q) as im:b=np.array(im.convert('RGB').resize((a.shape[1],a.shape[0]),Image.Resampling.LANCZOS))
 err=np.max(abs(a.astype(np.int16)-b),axis=2)
 return dict(median=float(np.median(err)),p95=float(np.percentile(err,95)),above_70_fraction=float((err>70).mean()))
out=dict(full={},body={})
for s in shots:
 name=s['id'];p=A/'review/color'/(name+'.png');q=A/'review/clay'/(name+'.png')
 if s['group']=='full' and p.exists() and q.exists():out['full'][name]=overlap(ext(p),ext(q))
 if s['group']=='detail' and 'before' in s and p.exists() and s['frame']>=70:
  out['body'][name]=detail(p,A/s['before'])
out['description']='Full figures: pixels whose max absolute RGB difference to background exceeds 12, outside a 3px dilation of the other pass, including similarly shaded interior surfaces. Exterior contour: first and last run of 3 pixels above 2 sRGB levels from the median 25-column background, per scanline. C26B detail regression: absolute max per-channel sRGB error vs reference at identical framing. Frames 66–69 deliberately intersect the new head and are visually reviewed separately.'
(A/'qa/contour_report.json').write_text(json.dumps(out,indent=2)+'\n')
print('Pairs',len(out['full']),'Details',len(out['body']))
for k,n in [('full','unmatched_ratio'),('body','above_70_fraction')]:print(k,sorted([(round(v[n],6),i) for i,v in out[k].items()],reverse=True)[:5])
