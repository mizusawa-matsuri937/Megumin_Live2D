from motion import *
import sys,os,runpy,tempfile
sys.path.insert(0,str(P/'team/03'))
import locks
from local import dual
res={}
Mesh=runpy.run_path(str(P.parent/'E01/src/hair_check.py'))['_geom']().Mesh
piv=np.array(source['head']['head'])
def project(d,cor):
 q={k:R.from_quat(v,scalar_first=True)for k,v in d['q'].items()}
 for a in 'LR':
  q['hair.'+a]=Y(-cor)*q['hair.'+a]
  q['hair_tip.'+a]=Y(cor*.6)*q['hair_tip.'+a]
 T=fk(q,np.zeros(3));shirt,sv=locks.fixture('shirt');s=shirt.copy()
 for ids,w in skin.batches(shirt,'shirt'):s[ids]=dual(shirt[ids],np.stack(list(w.values()),1),np.stack([T[k]for k in w]))
 cloth=Mesh(s,sv)
 out=[]
 for a in 'LR':
  v,f,ids,fi,w,C=locks.lock(a)
  m=np.stack([T[k]for k in ('head','hair.'+a,'hair_tip.'+a)])
  v=dual(v,w,m)
  base0=mov(T['head'],piv);v=base0+d['scale']*(v-base0)
  ans=Mesh(v,f).check(cloth)
  out.append([ans['contacts'],round(ans['distance_BU'],7)])
 return out
for d in json.load(open(base/'records/control.json')):
 if d['key'] and d['key'].startswith('walk'):
  m={}
  for angle in [0,6,10,14]:
   r=project(d,angle);m[angle]=r
   if min(a[1]for a in r)>.001:break
  print(d['name'],m,flush=True)
  res[d['name']]=m
json.dump(res,open(base/'records/hair.json','w'))
