from pathlib import Path
import numpy as np,json
A=Path(__file__).resolve().parents[1]
W=A/'work'; R=A/'records'
CHIN=np.array([.20603791,.00030545576,.37295612692832947])
Y0=.000244140625
H0=.980712890625-CHIN[2]
PARAM={'A01':(.060,.9512,.205,-3.4),'fit':(.032,.9505,.205,0)}
def transform(key):
 x,z,h,ang=PARAM[key]; s=h/H0;t=np.radians(ang);c=np.cos(t);d=np.sin(t)
 m=np.eye(4);m[:3,:3]=s*np.array([[c,0,d],[0,1,0],[-d,0,c]])
 m[:3,3]=[x,0,z]-m[:3,:3]@[0,Y0,CHIN[2]]
 return m
def dump(name,data):
 (R/name).write_text(json.dumps(data,indent=2,ensure_ascii=False)+'\n')
def file(name):return json.loads((R/name).read_text())
if __name__=='__main__':
 dump('transforms.json',{k:transform(k).tolist() for k in PARAM})
 v=np.load(W/'head_all.npy'); jaw=(v[:,0]>.14)&(abs(v[:,1])<.05)
 b=np.load(W/'body01.npz')['v']
 metrics={}
 for k,(x,z,h,a) in PARAM.items():
  vv=v
  hair=A/'research/locks/patch.npz'
  if k=='fit' and hair.exists():
   with np.load(hair) as obj:
    vv=v.copy();vv[obj['ids']]=obj['v']
  m=transform(k);u=vv@m[:3,:3].T+m[:3,3]
  chin=u[jaw][u[jaw][:,2].argmin()];top=u[u[:,2].argmax()]
  tips=[u[u[:,1]*d>0] for d in (-1,1)];tips=[t[t[:,2].argmin()] for t in tips]
  hw=np.ptp(u[:,1]);hz=top[2]-chin[2]
  shoulders=b[abs(b[:,2]-(chin[2]-.2*h))<.0005]
  metrics[k]=dict(pivot=[x,0,z],scale=h/H0,pitch=a,top=top.tolist(),chin=chin.tolist(),tips=[t.tolist() for t in tips],H=h,H_vertical=hz,heads=top[2]/h,projected_heads=top[2]/hz,width=hw,clothed_span_at_02H=np.ptp(shoulders[:,1]).item(),chin_to_clasp=(chin[2]-.8428)/h,chin_to_knot=(chin[2]-.9244355)/h)
 dump('measurement.json',metrics)
