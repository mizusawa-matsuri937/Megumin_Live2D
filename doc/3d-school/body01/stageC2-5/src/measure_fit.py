"""Silhouette and panel dimensions from mesh sections. Distances in Blender units."""
from pathlib import Path
import sys,numpy as np,json
D=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(D.parent/'stageC2-3b/src'))
from shape import gl
def section(v,f,z):
 above=v[:,2]>z
 a=above[f[:,0]];b=above[f[:,1]];c=above[f[:,2]]
 f=f[(a!=b)|(b!=c)]
 first=f.ravel();last=np.roll(f,-1,axis=1).ravel()
 keep=above[first]!=above[last]
 p,q=v[first[keep]],v[last[keep]]
 t=(z-p[:,2])/(q[:,2]-p[:,2])
 return p+(q-p)*t[:,None]
def width(x):
 a,b=float(x[:,1].min()),float(x[:,1].max())
 return [a,b,b-a]
def load(name):
 src=D/('braid' if name=='cord' else 'records')/(name+'.npz')
 q=np.load(src)
 return q['verts'].astype('d'),q['faces']
j,b,at=gl(D.parent/'stageC/compatible/C01_blender.glb')
v=(at(0).astype('d')+np.asarray(j['nodes'][0]['translation']))[:,[0,2,1]]*[1,-1,1]
f=at(3).reshape(-1,3)[np.load(D.parent/'stageC2-4/cuff/body.npz')['keep']]
f=f[v[f[:,0],2]>.81]
w,h=load('core')
result=dict(shoulder={},pieces={},reference='C24 and C25 dressed sections in BU, +Y = anatomical left')
for z in (.875,.880,.885,.89,.895,.900,.905,.910):
 lo=width(section(v,f,z));hi=width(section(w,h,z))
 rel=(hi[2]/lo[2]-1.)*100
 result['shoulder'][str(z)]=dict(C24=lo,C25=hi,span_percent_change=rel)
 print(z,round(lo[2],6),round(hi[2],6),'%+.3f%%'%rel)
for k in ['gold','blade','knot','mantle','cord','tailR','tailL','collar','binding']:
 p,q=load(k)
 result['pieces'][k]=dict(min=p.min(0).tolist(),max=p.max(0).tolist(),size=np.ptp(p,axis=0).tolist())
g=result['pieces']['gold'];d=g['size'][1]
b=result['pieces']['blade'];m=result['pieces']['mantle']
t=result['pieces']['tailL'];r=result['pieces']['tailR']
result['brooch_units']=dict(tie_width=b['size'][1]/d,shawl_span=m['size'][1]/d,tails_total_width=(t['max'][1]-r['min'][1])/d,clasp_to_tip=((g['min'][2]+g['max'][2])/2-b['min'][2])/d)
print(result['brooch_units'])
(D/'records/dimensions.json').write_text(json.dumps(result,indent=2)+'\n')
