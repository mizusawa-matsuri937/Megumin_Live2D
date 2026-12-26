"""Fit the four hidden coarse envelopes, preserve original mesh IDs, poles and axes."""
from pathlib import Path
import numpy as np, json, runpy
from landmarks import P,B,R,read,write
source=read(B/'E02/records/joints.json')
keys=('foot.L','foot.R','shin.L','shin.R')
api=runpy.run_path(str(B/'E01/src/joints.py'))
def tables():
 new=read(P/'records/joints.json')
 files=[P/'team/03'/s for s in ('proposal.json','foot_proposal.json')]
 options={k:v for f in files for k,v in read(f).items() if k in keys}
 assert set(options)==set(keys),list(options)
 for proxy in new['proxies']:
  key=proxy['key']
  if key not in keys:continue
  d=options[key]
  assert proxy['segments']==d['segments'] and proxy['parent']==d['parent']
  assert len(proxy['sections'])==len(d['sections'])
  assert proxy['sections'][0]==d['sections'][0] and proxy['sections'][-1]==d['sections'][-1]
  proxy['sections']=d['sections']
 new['calibration']['proxy_sections']=list(keys)
 write(P/'records/joints.json',api['validate'](new))
def ingest(s,J,world):
 # World loft converted into the original proxy's object space. Never edit visible surfaces.
 from mathutils import Vector
 result={}
 for o in s.objects:
  k=o.get('E01_key')
  if o.get('E01_kind')!='proxy' or k not in keys:continue
  p=next(x for x in J['proxies'] if x['key']==k)
  orig=next(x for x in source['proxies'] if x['key']==k)
  points,faces=api['proxy_mesh'](p);old,_=api['proxy_mesh'](orig)
  m=o.data;assert o.hide_render and m.users==1
  assert np.array_equal(faces,np.asarray([tuple(t.vertices) for t in m.polygons]))
  previous=np.array([world(o)@v.co for v in m.vertices])
  assert np.linalg.norm(previous-old,axis=1).max()<2e-6
  transform=world(o).inverted_safe()
  moved=np.where(np.linalg.norm(old-points,axis=1)>1.e-10)[0]
  assert len(moved)>0
  for idx in moved:m.vertices[int(idx)].co=transform@Vector(points[idx])
  m.update()
  result[k]={'points':len(points),'faces':len(faces),'moved':len(moved),
    'max_world_BU':float(np.linalg.norm(old-points,axis=1).max()),'object':o.name}
 assert set(result)==set(keys)
 return result
if __name__=='__main__':tables()
