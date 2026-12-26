"""Cross-view silhouette analysis, restricted to 2D masks in RAM. No generated image is resaved."""
from measure import *
from compare import oriented
from functools import lru_cache
@lru_cache(maxsize=45)
def readmask(file):
 return maskof(imgload(file))
def origins(m):
 l,t,r,b=box(m)
 L=b-t+1
 c=[]
 for j in range(t+round(.06*L),t+round(.28*L),4):
  runs=ranges(m[j],10)
  if len(runs)==1:c.append(sum(runs[0])/2)
 return t,L,float(np.median(c))
def overlay(file,reverse=False):
 m=readmask(file)
 top,L,c=origins(m)
 # Sample both footprints on the same object-relative grid. Translation and uniform scale only.
 y=(top+np.arange(1200)*(L-1)/1199).round().astype(int)
 x=(c+(-1 if reverse else 1)*np.arange(-465,466)*L/1200).round().astype(int)
 outside=(x<0)|(x>=m.shape[1])
 g=m[y[:,None],x.clip(0,m.shape[1]-1)[None,:]]
 g[:,outside]=False
 return g
def pair(pa,pb):
 A=overlay(pa);B=overlay(pb,True)
 def iou(q,r):return round(100*(q&r).sum()/max(1,(q|r).sum()),2)
 segs={'all':(0,1200),'arm':(0,420),'palm':(420,854),'tips':(854,1200)}
 scores={k:float(iou(A[i:j],B[i:j])) for k,(i,j) in segs.items()}
 scores['inlet_center_px']=[round(origins(readmask(f))[2],1) for f in (pa,pb)]
 scores['length_px']=[origins(readmask(f))[1] for f in (pa,pb)]
 scores['vertical_height_delta_pct']=round(100*(scores['length_px'][1]/scores['length_px'][0]-1),2)
 return scores
def available():
 for cand in ['H01','H02']:
  base=D/cand
  for one,other in [('front','back'),('left','right')]:
   if not (base/one).exists():continue
   for a in sorted((base/one).glob('*.png')):
    if one=='front' and a.stem!='v03':continue
    for b in sorted((base/other).glob('*.png')):
     yield cand,a,b,pair(a,b)
if __name__=='__main__':
 for n,a,b,s in available():print(n,a.parent.name,a.name,b.name,s)

