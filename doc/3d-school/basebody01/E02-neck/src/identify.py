"""Register a user crop to the original deliverable by coarse-to-fine native RGB matching."""
import numpy as np,sys,json
from PIL import Image
from pathlib import Path
def fftconvolve(u,v,mode):
 shape=tuple(np.array(u.shape)+v.shape-1)
 return np.fft.irfft2(np.fft.rfft2(u,s=shape,axes=(0,1))*np.fft.rfft2(v,s=shape,axes=(0,1)),s=shape,axes=(0,1))[v.shape[0]-1:u.shape[0],v.shape[1]-1:u.shape[1]]
P=Path(__file__).resolve().parents[1];I=P.parent/'E02-integrated'
photo=Image.open(sys.argv[1]).convert('RGB')
w,h=photo.size
def match(img,small):
 cost=np.zeros((img.shape[0]-small.shape[0]+1,img.shape[1]-small.shape[1]+1))
 for c in range(3):
  u=img[:,:,c];v=small[:,:,c];a,b=v.shape
  s=np.pad((u**2).cumsum(0).cumsum(1),((1,0),(1,0)))
  cost+=s[a:,b:]+s[:-a,:-b]-s[a:,:-b]-s[:-a,b:]-2*fftconvolve(u,v[::-1,::-1],mode='valid')+(v*v).sum()
 y,x=np.unravel_index(cost.argmin(),cost.shape)
 return (float(np.sqrt(max(cost[y,x],0)/small.size)),int(x),int(y))
scores=[]
for layer in ['bare','shoe']:
 for f in (I/'review'/layer).glob('*.png'):
  if layer=='shoe' and (I/'review/bare'/f.name).exists():continue
  im=Image.open(f);spec=json.loads((P.parent/'E02/records/shots.json').read_text())[f.stem]
  if im.height==2560:x0,y0=470,275;crop=im.crop((470,275,970,795))
  else:
   if f.stem not in ['neckL','upper','half_front']:continue
   x0,y0=0,0;crop=im
  factor=int(max(crop.size)/160)
  u=np.array(crop.resize((crop.width//factor,crop.height//factor)),float)
  for width in np.arange(0.039,0.095,.004):
   s=width*im.height/spec['scale']/w
   tw,th=round(w*s/factor),round(h*s/factor)
   if not(8<tw<u.shape[1] and 8<th<u.shape[0]):continue
   a=np.array(photo.resize((tw,th)),float)
   cost,x,y=match(u,a)
   scores.append((cost,f.stem,x0+x*factor,y0+y*factor,tw*factor))
print(sorted(scores)[:6])
cost,k,x,y,r=sorted(scores)[0]
im=Image.open(I/f'review/bare/{k}.png');pad=max(20,int(.09*r))
crop=im.crop((x-pad,y-pad,x+r+pad,y+int(r*h/w)+pad));u=np.array(crop,float)
ex=[]
for z in range(r-int(.05*r),r+int(.05*r)+1):
 q=np.array(photo.resize((z,round(z*h/w))),float)
 e,i,j=match(u,q);ex.append((e,k,x-pad+i,y-pad+j,z,round(z*h/w)))
e,k,x,y,l,m=sorted(ex)[0]
spec=json.loads((P.parent/'E02/records/shots.json').read_text())[k]
d=dict(camera=k,x=x,y=y,w=l,h=m,rmse=e)
if 'angle'in spec:print('range',np.array([y,y+m,y+.55*m,y+.61*m])*-(spec['scale']/im.height)+.578+.5*spec['scale'])
print(d)
(P/'qa/crop.json').write_text(json.dumps(d,indent=1)+'\n')
