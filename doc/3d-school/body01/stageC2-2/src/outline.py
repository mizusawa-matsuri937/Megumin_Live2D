"""Output numeric silhouette traces for plotting. The input files are read-only."""
from silhouettes import *
def cut(mask,cnt=83):
 top,h,x=origins(mask)
 spec=[]
 for iy in np.linspace(0,1,cnt):
  r=round(top+iy*(h-1))
  cols=ranges(mask[r],3)
  spec.append([[(i-x)/h,(j-x)/h] for i,j in cols])
 return spec
def trace(m,rev=False):
 t,l,c=origins(m)
 def reverse(p):return -p if rev else p
 curves=[]
 for p in np.linspace(0,1,501):
  y=t+round(p*(l-1))
  w=ranges(m[y],3)
  curves.append([[reverse((i-c)/l),reverse((j-c)/l)] for i,j in w])
 return curves
def qc(one,other):
 a=readmask(one);b=readmask(other)
 metrics=pair(one,other)
 if a.shape==b.shape:metrics['original_flip_iou']=round(float((a&b[:,::-1]).sum()/(a|b[:,::-1]).sum()*100),2)
 # Side views are prone to a mismatch in curl. Estimate offset of two tip-region row midpoints.
 def xc(m):
  t,h,c=origins(m);out=[]
  for q in [0.04,.36,.55,.72,.8,.9,.97]:
   y=round(t+(h-1)*q)
   x=np.flatnonzero(m[y]);out.append(round(100*((x[0]+x[-1])*.5-c)/h,2))
  return out
 v,w=xc(a),xc(b)
 metrics['central_x_delta_pct_length_in_stations_04_36_55_72_80_90_97']=[round(float(a+b),2) for a,b in zip(v,w)]
 return metrics
if __name__=='__main__':
 choices=json.loads((D/'records/shortlist.json').read_text())
 value={};graphs={}
 for cand,views in choices.items():
  value[cand]={};graphs[cand]={}
  for label,v in views.items():
   f=D/cand/label/(v+'.png')
   m=readmask(f)
   stats=scan(f)
   if label in ('front','back'):stats['digits']=oriented(f)
   stats['arm_top_px']=stats['rows']['4']['width']
   value[cand][label]=stats
   if label in ('left','right','front','back'):
    graphs[cand][label]=trace(m,label in ['back','right'])
  for name,primary,opposite in [('fb','front','back'),('lr','left','right')]:
   value[cand][name]=qc(D/value[cand][primary]['file'],D/value[cand][opposite]['file'])
   print(cand,name,value[cand][name])
 (D/'records/measurements.json').write_text(json.dumps(value,indent=2,ensure_ascii=False)+'\n')
 if '--traces' in sys.argv:print(json.dumps(graphs,separators=(',',':')))

