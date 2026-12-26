"""Central axis of the neck from actual horizontal intersections, before and after assembly."""
import numpy as np
import json,hashlib
from pathlib import Path
import sys
Q=Path(__file__).resolve().parent
A=Q.parents[1]
O=A.parent/'assembly01'
W=A/'work'
def data(path=None):
 d=np.load(W/'body01.npz')
 v=d['v'].astype('d');ids=d['ids'];faces=d['f'][d['mat']==22]
 if path is not None:
  patch=np.load(path)
  fids=patch['ids']
  k=np.searchsorted(ids,fids)
  assert np.all(ids[k]==fids)
  if 'v' in patch:v[k]=patch['v']
  else:
   m=d['matrix'];v[k]=patch['co']@m[:3,:3].T+m[:3,3]
 return v[faces]
def slices(t,z):
 tri=t[(t[:,:,2].min(1)<=z)&(t[:,:,2].max(1)>z)]
 nxt=tri[:,[1,2,0]]
 p=tri[:,:,2]<=z;q=nxt[:,:,2]<=z
 def cross(mask):
  a,b=tri[mask],nxt[mask]
  return a[:,:2]+(b[:,:2]-a[:,:2])*((z-a[:,2:3])/(b[:,2:3]-a[:,2:3]))
 a,b=cross(p&~q),cross(~p&q)
 w=a[:,0]*b[:,1]-a[:,1]*b[:,0]
 cx,cy=((a+b)*w[:,None]).sum(0)/(3*w.sum())
 # X values as seen by either orthographic side; low X is nape.
 lo,hi=a[:,0].min(),a[:,0].max()
 return [z,lo,hi,(lo+hi)/2,cx,cy,hi-lo,a[:,1].max()-a[:,1].min(),abs(w.sum())/2]
def calc(label,path=None):
 v=data(path)
 z=np.arange(938,965.01,.5)*.001
 sec=np.array([slices(v,t)for t in z])
 i0,i1,i2,i3,i4,i5=[np.argmin(abs(z-q*.001))for q in [938,940,950,956,960,964]]
 def segment(i,j):
  x=sec[i];y=sec[j]
  return dict(z_ends=[x[0],y[0]],dx=(y[1:5]-x[1:5]).tolist(),tilt_vs_Z_deg=np.degrees(np.arctan((y[1:5]-x[1:5])/(y[0]-x[0]))).tolist())
 return dict(label=label,patch_sha256=hashlib.sha256(path.read_bytes()).hexdigest() if path else None,measures_in_order=['rear','front','profile_midline','area_centroid'],section_keys=['z','nape_min_X','throat_max_X','profile_mid_X','centroid_X','centroid_Y','depth_X','width_Y','area_XY'],sections=sec.tolist(),at40_50=segment(i1,i2),at40_56=segment(i1,i3),at40_60=segment(i1,i4),at38_64=segment(i0,i5),peak_004BU_tilt_deg=np.max(abs(np.degrees(np.arctan((sec[8:i4+1,1:5]-sec[:i4+1-8,1:5])/.004))),0).tolist())
def main():
 src={'C26B':None,'A01':O/'research/neck/patch.npz'}
 if len(sys.argv)>1:src['A02']=Path(sys.argv[1]).resolve()
 result={}
 for label,path in src.items():
  r=calc(label,path);result[label]=r
  print(label)
  print('z min_x max_x mid_x centroid_x depth width')
  print(np.round(np.array(r['sections'])[::4][:,[0,1,2,3,4,6,7]],6))
  for k in ['at40_50','at40_56','at40_60','at38_64']:
   print(k,'dx',np.round(r[k]['dx'],5),'tilt',np.round(r[k]['tilt_vs_Z_deg'],2))
  print('peak local .004 BU tilt', np.round(r['peak_004BU_tilt_deg'],2))
 (Q/('measure.json'if len(sys.argv)==1 else 'measure_A02.json')).write_text(json.dumps(result,indent=1,ensure_ascii=False)+'\n')
if __name__=='__main__':main()
