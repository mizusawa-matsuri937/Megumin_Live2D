"""Read-only colour and projected-outline measurements on individual ImageGen references."""
from pathlib import Path
from PIL import Image
import numpy as np
import hashlib,json,sys
D=Path(__file__).resolve().parents[1]
def ranges(mask,minimum=5):
 d=np.diff(np.r_[0,mask.astype(int),0])
 return [(int(i),int(j-1)) for i,j in zip(np.flatnonzero(d==1),np.flatnonzero(d==-1)) if j-i>=minimum]
def maskof(img,offset=0):
 rgb=img[:,:,:3].astype(np.int16)
 bg=np.median(np.vstack([rgb[:12].reshape(-1,3),rgb[-12:].reshape(-1,3)]),axis=0)
 warm=rgb[:,:,0]-rgb[:,:,2]
 return (warm>max(5,round(bg[0]-bg[2])+12)+offset)&(rgb[:,:,0]>90)&(img[:,:,3]>160)
def box(mask):
 q,r=np.where(mask)
 if not len(q):return None
 return tuple(int(v) for v in [r.min(),q.min(),r.max(),q.max()])
def imgload(file):
 with Image.open(file) as im:
  x=np.array(im.convert('RGBA'))
 return x
def scan(file,offset=0):
 a=imgload(file);H,W=a.shape[:2]
 m=maskof(a,offset)
 l,t,r,b=box(m)
 L=b-t+1
 def row(p):
  y=int(round(t+p*(L-1)))
  return ranges(m[y],max(4,round(L*.003)))
 def quick(p):
  v=row(p)
  if not v:return None
  return dict(width=v[-1][1]-v[0][0]+1,runs=v)
 planes={str(i):quick(i/100) for i in [4,20,30,35,40,45,50,55,60,65,70,75,78,80,82,85,88,90,93,96,98]}
 rgb=a[:,:,:3][m]
 center=a[t+int(L*.13):t+int(L*.26),:,:3][m[t+int(L*.13):t+int(L*.26)]]
 waist=[(v[0][1]-v[0][0]+1,i) for i in range(22,48) if len((v:=row(i/100)))==1]
 fingers=[]
 for i,j in ranges((m[t+round(.80*L):b+1]).any(axis=0),round(.013*L)):
  y=int(np.nonzero(m[:,i:j+1])[0].max())
  xx=np.nonzero(m[y-1:y+1,i:j+1].any(0))[0]+i
  if not len(xx):continue
  fingers.append(dict(x=round(float(np.median(xx)),1),y=y,height_pct=round(100*(y-t)/(L-1),2)))
 vals=dict(file=str(file.relative_to(D)),sha256=hashlib.sha256(file.read_bytes()).hexdigest(),pixels=[W,H],bounds=[l,t,r,b],length=L,object_height_pct=round(100*L/H,2),width_length_ratio=round((r-l+1)/L,4),min_single_span_22_47=min(waist) if waist else None,forearm_median=np.median(center,axis=0).tolist(),surface_median=np.median(rgb,axis=0).tolist(),end_runs_80pct=fingers,rows=planes)
 return vals
if __name__=='__main__':
 paths=sorted(D.glob('H*/*/*.png'))
 if len(sys.argv)>1:paths=[Path(p).resolve() for p in sys.argv[1:]]
 for p in paths:
  x=scan(p)
  print(x['file'],x['pixels'],x['bounds'],x['object_height_pct'],x['width_length_ratio'],x['min_single_span_22_47'],x['forearm_median'],[v['height_pct'] for v in x['end_runs_80pct']])

