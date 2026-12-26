"""Geometric silhouette error against foreground masks; compare in the original panel's pixel units."""
from geometry import *
from cloud import align
def stats(x):
 return dict(mean=round(float(np.abs(x).mean()),3),p95=round(float(np.percentile(abs(x),95)),3),maximum=round(float(abs(x).max()),3))
def span(v,f,cloud,name):
 cx,cy,sg={'front':(278.5,799.5,1),'back':(283.5,797.5,-1),'inner':(96.5,794.5,1)}[name]
 dim=int(name!='inner');ys=np.arange(40,int(cy)-2);zs=(cy-ys-.5)*.25
 if cloud:
  idx=np.round(cy-v[:,2]*4-.5).astype(int);a=np.full(888,np.inf);b=-a;np.minimum.at(a,idx,v[:,dim]);np.maximum.at(b,idx,v[:,dim]);phys=np.c_[a[ys],b[ys]]
 else:phys=section(v,f,zs[::-1])[:,[dim,dim+3]][::-1]
 h=phys[:,::sg]*4*sg+cx;t=source[name+'_row'][ys].astype(float);t[:,1]+=1
 err=h-t
 x=dict(row_span_px=stats(err),ankle_and_calf_px=stats(err[ys<650]),lower_foot_px=stats(err[ys>=650]),sample_rows=len(ys))
 if not cloud and 'verbose'in sys.argv:
  print(name,'outliers',[(round(y),a.round(1).tolist())for y,a in zip(ys,err)if abs(a).max()>4][::12])
  print('sample',[(ys[i].item(),err[i].round(1).tolist())for i in [0,50,180,280,440,510,570,610,650,680,700,725,740,746,751]])
 return x
def report(values):
 out={}
 for what,(v,f,cloud)in values.items():
  out[what]={name:span(v,f,cloud,name)for name in ['front','inner','back']}
  print(what,[(n,o['row_span_px'],o['lower_foot_px']['mean'])for n,o in out[what].items()])
 return out
if __name__=='__main__':
 import sys
 g=base[0];k=local(np.load(W/'fitL.npz')['v']);q=g['f']
 v,f=align();out=report({'H35':(v,f,True),'F01':(k,q,False)})
 (P/'qa/profile.json').write_text(json.dumps(out,ensure_ascii=False,indent=1))
