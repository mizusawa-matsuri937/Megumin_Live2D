"""Map calibrated orthographic pixel centres to the A02 upper body and collar."""
from measure import *
def get(s='l120'):
 wh,c,o,scale=camera(s)
 source={}
 for name in ['collar','body']:
  with np.load(P/'work'/(name+'.npz')) as dat:
   d={k:dat[k] for k in dat.files}
  uv=(d['v']-c)@o;uv[:,:2]=uv[:,:2]*[scale,-scale]+wh
  uv=uv[d['f']]
  if name=='body':
   keep=d['v'][d['f'],2].max(1)>.89
   uv=uv[keep]
   for k in ['f','fi','mat','cn']:d[k]=d[k][keep]
  d.update(uv=uv,low=uv[:,:,:2].min(1),high=uv[:,:,:2].max(1))
  source[name]=d
 return source
def probe(src,x,y,s='l120'):
 p=np.array([x+.5,y+.5]);maxdepth=-np.inf;res={}
 for name,d in src.items():
  ix=np.nonzero(np.all((d['low']<=p)&(d['high']>=p),axis=1))[0]
  if not len(ix):continue
  P=d['uv'][ix]
  i=P[:,0,:2];j=P[:,1,:2]-i;k=P[:,2,:2]-i;r=p-i
  cross=lambda a,b:a[:,0]*b[:,1]-a[:,1]*b[:,0]
  det=cross(j,k);u=cross(r,k)/det;v=cross(j,r)/det;w=1-u-v
  bary=np.stack([w,u,v],1)
  z=(bary*P[:,:,2]).sum(1);z[bary.min(1)<0]=-np.inf
  k=z.argmax()
  if z[k]<=maxdepth:continue
  maxdepth=z[k];t=ix[k];b=bary[k];f=d['f'][t]
  point=b@d['v'][f];normal=b@d['cn'][t];normal/=np.linalg.norm(normal);vol=.54*abs(normal[0])-.255*normal[1]+.83*normal[2]
  res=dict(px=[x,y],mesh=name,material=str(d['names'][d['mat'][t]]),fi=int(d['fi'][t]),point=point.tolist(),normal=normal.tolist(),
           studio_volume=float(vol),incidence=float(normal@camera(s)[2][:,2]),attrs={n:float(b@d[n][f]) for n in d if n.startswith('C26')})
 return res
if __name__=='__main__':
 s='l120';p=get(s)
 color=np.array(Image.open(src(s)));g=np.array(Image.open(src(s,'clay')))
 report=[]
 for u,v in [(125,106),(145,108),(169,110),(189,111),(205,110),(175,123),(160,130),(164,100),(170,95),(215,123),(149,140),(130,153)]:
  x,y=np.rint([673.94+(u-140)/1.6078,523.13+(v-100)/1.6078]).astype(int).tolist()
  val=probe(p,x,y,s)
  if val:
   val.update(screen=[u,v],color=color[y,x].tolist(),clay=g[y,x].tolist())
   print((u,v),(x,y),val['material'],np.round(val['point'],5),np.round(val['normal'],3),round(val['studio_volume'],3),{k:round(v,2)for k,v in val['attrs'].items() if v>0},color[y,x],g[y,x])
   report.append(val)
 (Q/'probes.json').write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n')
