"""Find the actual surface on local orthographic rays. Used as a numerical guide only."""
import json,numpy as np
from pathlib import Path
A=Path(__file__).resolve().parents[1]
views={v['id']:v for v in json.loads((A.parent/'assembly02/records/shots.json').read_text())}
def read(name):
 with np.load(A/'work'/(name+'.npz')) as z:return dict(z)
def projection(d,key,roi=None):
 view=views[key];M=np.array(view['m']);origin=M[:3,3];axis=M[:3,:3];px=max(view['w'],view['h'])/view['scale']
 uv=(d['v']-origin)@axis;uv[:,:2]=uv[:,:2]*[px,-px]+[view['w']/2,view['h']/2]
 fi=d['f']
 if roi:
  ok=(np.abs(uv[:,0]-roi[0])<=roi[2])&(np.abs(uv[:,1]-roi[1])<=roi[3])
  idx=np.nonzero(ok[fi].any(axis=1))[0]
 else: idx=np.arange(len(fi))
 p=uv[fi[idx]]
 high=p[:,:,:2].max(1);low=p[:,:,:2].min(1)
 def cast(x,y):
  q=np.array([x+.5,y+.5]);I=np.where(((q>=low)&(q<=high)).all(1))[0]
  if not len(I):return
  left=p[I,0,:2];r=q-left;u=p[I,1,:2]-left;v=p[I,2,:2]-left
  det=lambda a,b:a[:,0]*b[:,1]-a[:,1]*b[:,0]
  D=det(u,v);t=det(r,v)/D;l=det(u,r)/D
  bary=np.stack([1-t-l,t,l],axis=1)
  depth=(bary*p[I,:,2]).sum(1);depth[bary.min(1)<0]=-np.inf
  j=np.argmax(depth)
  if not np.isfinite(depth[j]):return
  k=idx[I[j]];tri=fi[k];b=bary[j];co=b@d['v'][tri];n=b@d['cn'][k];n=n/np.linalg.norm(n)
  a={name:float(b@arr[tri] if arr.ndim==1 else arr[k]@b)for name,arr in d.items() if name.startswith('C26') or name=='Dye blend'}
  return dict(x=x,y=y,mat=int(d['mat'][k]),point=co.tolist(),normal=n.tolist(),facing=float(axis[:,2]@n),V=float(.54*abs(n[0])-.255*n[1]+.83*n[2]),fi=int(d['fi'][k]),**a)
 return cast
if __name__=='__main__':
 result={}
 for name,key,x,y,xs,ys in [('collar','rearL',884,909,[815,858,900,940,1000],[855,885,916,946,980]),('shawl','half_l90',755,1110,[696,738,765,795,830],[1074,1086,1097,1110,1123,1138,1150]),('belt','belt',760,360,[363,534,767,870,976],[276,350,382,445]),('waist','waist',610,635,[530,563,588,668,689],[597,680]),('coat','coat',375,1121,[373,375,379,384],[1119,1121,1124])]:
  d=read(name);cast=projection(d,key,(x,y,510 if key=='belt' else 190,175))
  result[name]=[v for xx in xs for yy in ys if (v:=cast(xx,yy)) is not None]
  print(name)
  for v in result[name]:
   if v['x'] not in [900,765,738,767,976,563,668,375,379]:continue
   print(v['x'],v['y'],v['mat'],np.round(v['point'],5),np.round(v['normal'],2),'V',round(v['V'],3),[(k.split()[-1],round(val,3))for k,val in v.items() if (k.startswith('C26') or k=='Dye blend')and abs(val)>.001])
 (A/'records/rays.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))

