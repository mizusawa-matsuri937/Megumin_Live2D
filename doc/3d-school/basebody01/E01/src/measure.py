from pathlib import Path
import numpy as np,json
E=Path(__file__).resolve().parents[1]
def bounds(v):
 if not len(v):return []
 return np.array([v.min(0),v.max(0),(v.min(0)+v.max(0))/2,np.ptp(v,axis=0)]).round(7).tolist()
def sec(v,f,z):
 zz=v[:,2]
 f=f[((zz[f[:,0]]<z)!=(zz[f[:,1]]<z))|((zz[f[:,0]]<z)!=(zz[f[:,2]]<z))]
 edge=np.concatenate([f[:,[0,1]],f[:,[1,2]],f[:,[2,0]]]);a,b=edge.T
 k=(zz[a]<z)!=(zz[b]<z)
 a,b=a[k],b[k];p,q=v[a],v[b]
 return (p+(q-p)*((z-p[:,2])/(q[:,2]-p[:,2]))[:,None])[:,:2]
def sections():
 s=np.load(E/'work/shell.npz');v=s['V'];f=s['F'];i=s['I']
 res={}
 for name,idx,zz in [('neck',[22],[.938,.94,.943,.946,.95,.954,.958,.96,.964,.968,.972,.976,.98,.984,.988]),('shirt',[0,3,25],[.916,.91,.905,.9,.89,.88,.87,.86,.85,.84,.83,.82,.80,.78,.76,.745,.73,.71,.69,.68,.66,.64,.62,.6,.58]),('skin',[7,37,38],[.49,.50,.51,.52,.53,.54,.55,.56,.57,.58,.59,.60,.61]),('sock',[8,9,10,37,38],[.475,.46,.44,.42,.40,.38,.36,.34,.32,.30,.28,.26]),('boot',[12,16],[.235,.21,.19,.17,.15,.13,.11,.09,.07,.05,.03,.02,.01])]:
  ff=f[np.isin(i,idx)];print(name)
  for z in zz:
   p=sec(v,ff,z)
   if name=='shirt' and z<.85:p=p[abs(p[:,1])<.093]
   if not len(p):continue
   ps=[p] if name in ['neck','shirt'] else [p[p[:,1]>0],p[p[:,1]<0]]
   res[name+str(z)]=[bounds(t) for t in ps]
   print(z,*[' '.join('%6.2f'%a for a in (np.array(bounds(t)[2:]).ravel()*1000)) for t in ps if len(t)])
 (E/'records/slices.json').write_text(json.dumps(res,indent=1))
if __name__=='__main__':sections()
