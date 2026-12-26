import sys,numpy as np,json
from pathlib import Path
P=Path(__file__).resolve().parents[1];W=P/'work'
sys.dont_write_bytecode=True;sys.path.insert(0,str(P.parent/'E01/src'))
import hair_check
Mesh=hair_check._geom().Mesh
a=np.load(W/'shoes.npz');result={}
for i,s in enumerate('LR'):
 d=np.load(W/(s+'.npz'));v=np.load(W/('fit'+s+'.npz'))['v']
 f=d['f'];surf=Mesh(v,f);test,ids=surf.check(surf,ignore_shared=True,overlap_only=True,contact_cap=100000)
 print(s,'self',test['contacts'],test['cross'],test.get('sample_min'),test.get('sample_max'))
 result[s]={'self':test}
 if len(ids):
  part=(d['parent'][ids[:,:2].astype(int)]-648)//92
  print('regions',np.unique(np.sort(np.maximum(-1,part),1),axis=0,return_counts=True))
  np.save(W/('bad'+s+'.npy'),ids)
 for key in a.files:
  if not (key.endswith('__v')and 'Court.'+s+' ' in key):continue
  name=key[:-3];from sock import resock;o=Mesh(resock(a[key],1-2*i) if "Ankle" in name else a[key],a[name+"__f"]);r=surf.check(o)
  result[s][name]=r
  if r['contacts'] or i==0:print(name.split('|')[-1].split('·')[0],r['contacts'],round(1000*r['distance_BU'],4),np.round(np.array(r.get('sample_min',r['point_a']))*1000,2),np.round(np.array(r.get('sample_max',r['point_b']))*1000,2))
(P/'qa/contacts.json').write_text(json.dumps(result,indent=1,ensure_ascii=False))
