"""Infer which approved A01 side camera the supplied crop came from by sampled image registration.
Only reports numeric differences and framing. The supplied image is not written into the project.
"""
from pathlib import Path
from PIL import Image
import sys,json
import numpy as np
Q=Path(__file__).resolve().parent
O=Q.parents[2]/'assembly01'
def score(a,b,v,step):
 # Inverse similarity from screenshot pixel centres to A01 source pixel centres.
 y,x=np.mgrid[3:len(b):step,3:b.shape[1]:step].reshape(2,-1)
 w,h=a.shape[1],a.shape[0]
 dx=(x+.5-b.shape[1]/2).astype('f')
 dy=(y+.5-b.shape[0]/2).astype('f')
 ref=b[y,x].astype('f')
 best=(None,1e9)
 for pos in range(0,len(v),96):
  q=v[pos:pos+96].astype('f');cx,cy,s=q.T
  xx=cx[:,None]+s[:,None]*dx-.5
  yy=cy[:,None]+s[:,None]*dy-.5
  valid=(xx>=0)&(xx<w-1)&(yy>=0)&(yy<h-1)
  ix=np.clip(xx.astype('i'),0,w-2)
  iy=np.clip(yy.astype('i'),0,h-2)
  fx=xx-ix;fy=yy-iy
  sample=a[iy,ix]*(1-fx)*(1-fy)+a[iy,ix+1]*fx*(1-fy)+a[iy+1,ix]*(1-fx)*fy+a[iy+1,ix+1]*fx*fy
  err=np.where(valid,abs(ref-sample),255).mean(1)
  j=err.argmin()
  if err[j]<best[1]:best=(q[j],float(err[j]))
 return best
def fit(p,s,b):
 a=np.asarray(Image.open(p).convert('L'))
 m=np.array(s['m'])
 c=(np.array([.016183404,.0005417,.94876522])-m[:3,3])@m[:3,:3]
 k=max(s['h'],s['w'])/s['scale']
 x=s['w']/2+c[0]*k;y=s['h']/2-c[1]*k
 fit=[x+(b.shape[1]/2-430)*k/4700,y+(b.shape[0]/2-233)*k/4700,k/4700]
 for radius,step in [(70,22),(18,13),(5,9),(1.5,6),(.48,2)]:
  test=fit+np.stack(np.meshgrid(*[np.linspace(-radius,radius,9)*k/4700]*2+[np.linspace(-radius/325,radius/325,9)*k/4700]),axis=-1).reshape(-1,3)
  fit,err=score(a,b,test,step)
  if step==22 and err>14:break
 return dict(id=s['id'],center_to_a01_px=fit[:2].tolist(),source_px_per_screenshot_px=float(fit[2]),sampled_mean_abs_luma_error=err,last_step=step,camera_ppbu=k,estimated_screenshot_ppbu=k/float(fit[2]))
def main():
 b=np.asarray(Image.open(sys.argv[1]).convert('L'))
 results=[]
 for shot in json.load(open(O/'records/shots.json')):
  if shot['angle']<60 or shot['angle']>136:continue
  if shot['group']=='detail':continue
  p=O/'review/color'/(shot['id']+'.png')
  s=fit(p,shot,b);results.append(s);print(s['id'],s['last_step'],round(s['sampled_mean_abs_luma_error'],3))
 results.sort(key=lambda q:q['sampled_mean_abs_luma_error'])
 print(results[0])
 (Q/'registration.json').write_text(json.dumps(dict(input_shape=b.shape,alignments=results),indent=2)+'\n')
if __name__=='__main__':main()
