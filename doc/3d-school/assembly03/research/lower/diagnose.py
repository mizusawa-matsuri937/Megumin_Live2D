"""Technical probes of A02 surface parameters in the authorised lower-body exports."""
from scan import *
import sys
sys.path.insert(0,str(D.parent/'collar'))
from measure import camera, project
def load(name):
 with np.load(D.parent.parent/'work'/(name+'.npz')) as dat:
  return {k:dat[k] for k in dat.files}
def prep(s):
 d=load(s)
 wh,c,o,scale=camera(s)
 uv=(d['v']-c)@o
 uv[:,:2]=uv[:,:2]*[scale,-scale]+wh
 uv=uv[d['f']]
 d.update(uv=uv,lo=uv[:,:,:2].min(1),hi=uv[:,:,:2].max(1),axis=o[:,2])
 return d
def point(d,x,y):
 p=np.array([x+.5,y+.5])
 ix=np.nonzero(np.all((d['lo']<=p)&(d['hi']>=p),axis=1))[0]
 if not len(ix):return None
 uv=d['uv'][ix]
 r=uv[:,0,:2];j=uv[:,1,:2]-r;k=uv[:,2,:2]-r;t=p-r
 cross=lambda a,b:a[:,0]*b[:,1]-a[:,1]*b[:,0]
 det=cross(j,k)
 with np.errstate(divide='ignore',invalid='ignore'):
  u=cross(t,k)/det;v=cross(j,t)/det;w=1-u-v
  bary=np.stack([w,u,v],1)
  z=(bary*uv[:,:,2]).sum(1)
 z[~np.isfinite(z) | (bary.min(1)<0)]=-np.inf
 if not np.isfinite(z.max()):return None
 k=z.argmax();i=ix[k];b=bary[k];f=d['f'][i]
 xyz=b@d['v'][f];normal=b@d['cn'][i];normal/=np.linalg.norm(normal)
 obs=float(normal@d['axis']);vol=.54*abs(normal[0])-.255*normal[1]+.83*normal[2]
 return dict(px=[x,y],fi=int(d['fi'][i]),vi=d['ids'][f].tolist(),material=str(d['names'][d['mat'][i]]),
             xyz=xyz.tolist(),normal=normal.round(6).tolist(),studio=round(float(vol),4),incidence=round(obs,4),
             dye=round(float(b@d['Dye blend'][i]),4),attrs={n.split(' · ')[-1]:round(float(b@d[n][f]),4) for n in d if n.startswith('C26') and abs(b@d[n][f])>1.e-4})
def recorded(s,cases):
 d=prep(s)
 modes={'color':A/'color','clay':A/'clay','base':D.parent/'basecolor'}
 imgs={k:rgb(v/(s+'.png')) for k,v in modes.items()}
 data=[]
 for x,y in cases:
  val=point(d,x,y)
  if not val:print(s,x,y,'no data');continue
  val.update({k:v[y,x].tolist() for k,v in imgs.items()})
  print(s,(x,y),val['fi'],val['material'],val['dye'],val['attrs'],val['incidence'],val['studio'],val['color'],val['base'])
  data.append(val)
 return data
def compare_base(cases):
 w,h=390,200
 sheet=Image.new('RGB',(3*w,(h+22)*len(cases)),(245,247,249))
 draw=ImageDraw.Draw(sheet)
 for i,(s,x,y,width) in enumerate(cases):
  for j,(mode,path) in enumerate([('A02',A/'color'),('Clay',A/'clay'),('Base',D.parent/'basecolor')]):
   height=round(width*h/w)
   with Image.open(path/(s+'.png')) as im:
    w0=x-width//2;h0=y-height//2
    crop=im.crop((w0,h0,w0+width,h0+height)).resize((w-4,h-4),Image.Resampling.NEAREST)
    sheet.paste(crop,(j*w+2,i*(h+22)+23)); draw.text((j*w+4,i*(h+22)+3),f'{mode} {s} ({x},{y})  {width} px','black',font_size=14)
 sheet.save(D/'layers.png')
if __name__=='__main__':
 compare_base([('coat',375,1121,92),('knees',754,191,120),('boots',177,191,110),('boots',176,237,120)])
 pts={
  'coat':[(x,1121) for x in range(368,384)]+[(375,y) for y in [1116,1118,1124,1125,1128]],
  'knees':[(x,188) for x in [741,743,745,747,749,750,752,756,760,762,765,771,774]],
  'boots':[(x,189) for x in range(171,182)]+[(177,y) for y in [149,161,178,194,201,207,233,242]]}
 results={n:recorded(n,p) for n,p in pts.items()}
 (D/'layers.json').write_text(json.dumps(results,indent=1,ensure_ascii=False)+'\n')
