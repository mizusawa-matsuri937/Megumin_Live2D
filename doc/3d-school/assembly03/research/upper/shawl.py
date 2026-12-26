"""Calibrated ray sampling of the A02 shawl and matching dye-only and clay tests."""
from pathlib import Path
import json
import numpy as np
from PIL import Image
HERE=Path(__file__).resolve().parent
A=HERE.parents[1]
BASE=HERE.parents[2]/'assembly02'
def read(p):return json.loads(p.read_text())
def load():
 data=np.load(A/'work/shawl.npz')
 q=read(A/'records/trees.json')['C26B · 金黄色披肩 | shawl']
 assert q['Main plane']['interpolation_type']=='SMOOTHSTEP'
 assert np.allclose([q['Main plane']['inputs'][t] for t in ['1 From Min','2 From Max']],[.145,.385])
 assert np.allclose(q['Key plane']['inputs']['1 Vector'],[.54,-.255,.83])
 assert np.allclose(q['Back plane']['inputs']['1 Vector'],[-.54,-.255,.83])
 return {k:data[k] for k in data.keys()}
def smooth(a,b,x):
 t=np.clip((x-a)/(b-a),0,1);return t*t*(3-2*t)
def volume(n):return .54*np.abs(n[...,0])-.255*n[...,1]+.83*n[...,2]
def set_cam(data,s='half_l90'):
 shot=next(i for i in read(BASE/'records/shots.json') if i['id']==s)
 m=np.array(shot['m']);wh=np.array([shot['w'],shot['h']])
 proj=(data['v']-m[:3,3])@m[:3,:3]
 proj[:,:2]=proj[:,:2]*[1,-1]*wh.max()/shot['scale']+wh/2
 # Restrict candidate faces to the side in front of camera. Resolve nearest at all queried pixels.
 keep=(data['v'][data['f'],1].max(1)>.06)
 tri=proj[data['f'][keep]]
 t_idx=np.flatnonzero(keep)
 rgb={k:np.asarray(Image.open(v).convert('RGB')) for k,v in [
   ('color',BASE/'review/color'/(s+'.png')),('clay',BASE/'review/clay'/(s+'.png')),
   ('dye',HERE.parent/'basecolor'/(s+'.png'))]}
 return dict(tri=tri,t_idx=t_idx,lo=tri[:,:,:2].min(1),hi=tri[:,:,:2].max(1),rgb=rgb)
def probe(data,camera,x,y):
 c=camera;u,v=x+.5,y+.5
 k=np.flatnonzero((c['lo'][:,0]<=u)&(c['hi'][:,0]>=u)&(c['lo'][:,1]<=v)&(c['hi'][:,1]>=v))
 if not len(k):return None
 tri=c['tri'][k];t=tri[:,0,:2];p=tri[:,1,:2]-t;q=tri[:,2,:2]-t;b=np.array([u,v])-t
 cross=lambda a,b:a[:,0]*b[:,1]-a[:,1]*b[:,0]
 det=cross(p,q)
 with np.errstate(divide='ignore',invalid='ignore'):
  j=cross(b,q)/det;l=cross(p,b)/det
 weights=np.stack([1-j-l,j,l],1)
 z=np.where((weights>=0).all(1),(weights*tri[:,:,2]).sum(1),-np.inf)
 i=z.argmax()
 if not np.isfinite(z[i]):return None
 b=weights[i];t=c['t_idx'][k[i]];f=data['f'][t]
 d=b@data['v'][f];n=b@data['cn'][t];n/=np.linalg.norm(n)
 vol=volume(n);attrs={k:float(b@v[f]) for k,v in data.items() if k.startswith('C26B')}
 return dict(point=d.tolist(),normal=n.tolist(),studio_volume=float(vol),main_plane=float(smooth(.145,.385,vol)),
        attrs=attrs,face=int(data['fi'][t]),material=int(data['mat'][t]),xy=[int(x),int(y)],
        **{k:np.median(a[y-1:y+2,x-1:x+2],axis=(0,1)).astype(int).tolist() for k,a in c['rgb'].items()})
def suggestion(row):
 # Analytical estimate before lighting. These are not render pixels.
 x,y,z=row['point'];nx,ny,nz=row['normal']
 weight=.78*smooth(.10,.119,y)*smooth(.8375,.843,z)*(1-smooth(.853,.858,z))*smooth(.64,.81,ny)*smooth(.15,.35,nz)*(1-smooth(.015,.042,abs(x-.033)))
 plane=row['main_plane']
 def R(t):
  l=.4396571815*(1-t)+.8631572127*t
  return int(round(255*(1.055*l**(1/2.4)-.055)))
 return dict(raw_dye_prediction_R=R(plane),proposed_weight=float(weight),
             proposed_dye_prediction_R=R(plane+weight*(1-plane)))

if __name__=='__main__':
 data=load();report={}
 for s in ['half_l90','locksL']:
  c=set_cam(data,s)
  coords=([(x,y) for y in [1072,1087,1097,1107,1119,1130,1150,1160] for x in [685,710,730,750,767,782,795,810,834]] if s=='half_l90' else [(960,1060),(1160,1083),(1270,1103),(1195,1235)])
  report[s]=[]
  for x,y in coords:
   r=probe(data,c,x,y)
   if r is None:continue
   r['estimate']=suggestion(r)
   report[s].append(r)
  err=[abs(r['estimate']['raw_dye_prediction_R']-r['dye'][0]) for r in report[s]]
  print(s,len(err),'average and max red level error',np.mean(err),max(err))
 (HERE/'shawl.json').write_text(json.dumps(report,indent=1)+'\n')
