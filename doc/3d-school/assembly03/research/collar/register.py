"""Match a user screenshot to a single A02 render by isotropic rescaling and translation."""
import sys
from measure import *
def fit(s,target):
 p=project(s,[.034,.025,.9395])
 wh,c,o,sc=camera(s)
 t=np.array(target.convert('RGB'),float)
 with Image.open(src(s)) as im:
  side=round(.12*sc)
  off=(p-side/2).astype(int)
  base=np.array(im.crop((*off,*(off+side))).convert('RGB'),float);p-=off
 # A sparse grid for the coarse search then all pixels for refinement
 def score(opt,step):
  xy=np.arange(step//2,t.shape[1],step)-139.5
  yy=np.arange(step//2,t.shape[0],step)-99.5
  i=p[0]+(xy+opt[0])*sc/opt[2]-.5
  j=p[1]+(yy+opt[1])*sc/opt[2]-.5
  x,y=np.clip(i.astype(int),0,side-2),np.clip(j.astype(int),0,side-2)
  f,g=(i-x)[None,:,None],(j-y)[:,None,None]
  y=y[:,None]
  v=(1-g)*((1-f)*base[y,x]+f*base[y,x+1])+g*((1-f)*base[y+1,x]+f*base[y+1,x+1])
  return float(np.mean(abs(v-t[step//2::step,step//2::step])))
 opt=np.array(min(((a,b,c)for a in range(-52,60,10)for b in range(-42,46,10)for c in range(3000,5201,200)),key=lambda v:score(v,12)),float)
 for step in [6,3,1]:
  for delta in [5,2,1,.5,.2,.1,.05,.02,.01]:
   if step==6 and delta<.5 or step==3 and (delta>1 or delta<.1) or step==1 and delta>.2:continue
   for _ in range(4):
    prev=opt.copy()
    for i in range(3):
     opt=min([opt+k*np.eye(3)[i]*(delta if i<2 else delta*30)for k in (0,1,-1)],key=lambda v:score(v,step))
    if np.all(prev==opt):break
 return dict(FOV_BU=280/opt[2],center_px=(p+off+opt[:2]*sc/opt[2]).tolist(),scale=opt[2]/sc,mean_abs=score(opt,1))
if __name__=='__main__':
 target=Image.open(sys.argv[1])
 report={}
 for s in ['l120','l135','l105','rearL','napeL','neckL','jawL','half_l90','l90','half_l135']:
  report[s]=fit(s,target)
  print(s,report[s],flush=True)
 (Q/'registration.json').write_text(json.dumps(report,indent=2)+'\n')
