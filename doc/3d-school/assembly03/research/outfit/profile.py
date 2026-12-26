"""Trace exact A02 projected pixel centers to exported C26B panel faces and node inputs."""
import numpy as np
import json
from pathlib import Path
from PIL import Image
from functools import lru_cache
Q=Path(__file__).resolve().parent
A=Q.parents[1]
R=A.parent/'assembly02'
cams={s['id']:s for s in json.loads((R/'records/shots.json').read_text())}
trees=json.loads((A/'records/trees.json').read_text())
samples=[('belt',976,349,42),('belt',775,358,42),('waist',563,683,16),('waist',668,606,12),('belt',922,448,24)]
@lru_cache(maxsize=2)
def load(shot):
 with np.load(A/'work'/(shot+'.npz'))as d: m={k:d[k] for k in d.files}
 c=cams[shot]; mat=np.array(c['m']);u=(m['v']-mat[:3,3])@mat[:3,:3]
 u[:,:2]=u[:,:2]*[c['w']/c['scale'],-c['w']/c['scale']]+c['w']/2
 uv=u[m['f']]
 return m,uv,uv[:,:,:2].min(1),uv[:,:,:2].max(1),np.asarray(Image.open(Q.parent/'basecolor'/(shot+'.png')).convert('RGB'))
def hit(shot,x,y):
 m,uv,lo,hi,im=load(shot)
 p=np.array([x+.5,y+.5])
 sel=np.flatnonzero((lo[:,0]<=p[0])&(lo[:,1]<=p[1])&(hi[:,0]>=p[0])&(hi[:,1]>=p[1]))
 if not len(sel):return
 v=uv[sel];a,b,c=v[:,0,:2],v[:,1,:2],v[:,2,:2]
 cross=lambda A,B:A[:,0]*B[:,1]-A[:,1]*B[:,0]
 d=cross(b-a,c-a)
 w1=cross(p-a,c-a)/d;w2=cross(b-a,p-a)/d
 weights=np.stack([1-w1-w2,w1,w2],1)
 depths=(weights*v[:,:,2]).sum(1)
 depths[weights.min(1)<-1.e-9]=-np.inf
 i=depths.argmax()
 if not np.isfinite(depths[i]):return
 j=sel[i];f=m['f'][j];w=weights[i]
 co=w@m['v'][f]
 n=w@m['cn'][j];n/=np.linalg.norm(n)
 attr={name:float(w@m['C26B · '+name][f]) for name in ['Form','Folds','Carrier','Layers','Linen']}
 s=float(n@[.54,-.255,.83])
 return dict(pixel=[x,y],mat=str(m['names'][m['mat'][j]]),fi=int(m['fi'][j]),ids=m['ids'][f].tolist(),xyz=co.tolist(),normal=n.tolist(),support=s,inner=attr['Form']+s*(1-attr['Carrier']),attributes=attr,base=im[y,x].tolist())
def estimate(rec):
 group=trees['C26B · '+rec['mat'].split('|')[-1].strip()]
 def input_of(name,k): return group[name]['inputs'][k]
 def factor(name):
  node=group[name]
  assert node['interpolation_type']=='SMOOTHSTEP' and node['clamp']
  amin,amax,vmin,vmax=[node['inputs'][k]for k in ('1 From Min','2 From Max','3 To Min','4 To Max')]
  u=np.clip((rec['inner']-amin)/(amax-amin),0,1)
  return vmin+(3-2*u)*u*u*(vmax-vmin)
 def mix(name,w,a=None):
  a=np.array(input_of(name,'1 Color1')[:3]) if a is None else a
  return a*(1-w)+np.array(input_of(name,'2 Color2')[:3])*w
 def srgb(c):
  return np.rint(255*np.where(c>.0031308,1.055*c**(1/2.4)-.055,12.92*c)).astype(int)
 w=rec['attributes']['Folds']*input_of('Fold strength','1 Value')
 d=mix(next(n for n in group if n.startswith('Dye')),factor('Main plane'))
 c=mix('Fold light',factor('Half light'),d)
 raw=srgb(mix('Inner fold',w,c))
 return dict(no_fold_color=srgb(c).tolist(),fold_color=raw.tolist(),weight=w,max_channel_delta=int(np.max(abs(raw-rec['base']))))
def crossref(p):
 out={}
 for name in ('waist','hem','belt','front','l15','r15','l45','r45','above','below'):
  c=cams[name];m=np.asarray(c['m'])
  q=(p-m[:3,3])@m[:3,:3];scale=max(c['w'],c['h'])/c['scale']
  out[name]=np.floor(np.array([c['w'],c['h']])/2+q[:2]*[scale,-scale]).astype(int).tolist()
 return out
def main():
 report=[]
 checks=[]
 for shot,x,y,r in samples:
  print(shot,x,y)
  for dx,dy in [(-r,0),(-r//2,0),(0,0),(r//2,0),(r,0),(0,-r),(0,r)]:
   e=hit(shot,x+dx,y+dy)
   if not e:continue
   report.append(dict(shot=shot,**e))
   print(dx,dy,e['fi'],np.round(e['xyz'],6),np.round(e['normal'],3),np.round([e['support'],e['inner'],*[v for v in e['attributes'].values()]],3),e['base'],e['mat'])
  left,focus,right=[hit(shot,u,y)for u in (x-r,x,x+r)]
  center=np.asarray(focus['xyz'])
  inward=float(((np.array(left['xyz'])+right['xyz'])/2-center)@focus['normal'])
  checks.append(dict(shot=shot,center=focus,projected_approx=crossref(center),horizontal_spacing=r,sag_along_normal_BU=inward,**estimate(focus)))
 (Q/'profile.json').write_text(json.dumps(dict(profiles=report,checks=checks),indent=2,ensure_ascii=False)+'\n')
if __name__=='__main__':main()
