"""A02 lower garment review. Colour / clay comparison, no edits to the inputs."""
from pathlib import Path
from PIL import Image, ImageDraw
import numpy as np,json,hashlib

D=Path(__file__).resolve().parent
R=D.parents[2]
A=R/'assembly02/review'
C=R/'body01/stageC2-6b/review'
FULL=['front']+['r%d'%i for i in range(15,180,15)]+['back']+['l%d'%i for i in range(165,0,-15)]+['above','below']
DETAIL=['coat','legs','knees','boots','laces','sole']
def rgb(path):
    with Image.open(path) as i:return np.array(i.convert('RGB'))
def gray(im):
    g=(2*im[...,0].astype('int16')+3*im[...,1].astype('int16')+im[...,2]+3)//6
    return ((g[:-2,:-2]+g[:-2,1:-1]+g[:-2,2:]+g[1:-1,:-2]+g[1:-1,1:-1]+g[1:-1,2:]+g[2:,:-2]+g[2:,1:-1]+g[2:,2:]+4)//9)
def rank(c,d,r):
    # For each pair of opposing neighbours pick the darker neighbour.
    # Lowest pair contrast penalizes seam runs. Second-lowest also catches
    # spots touching one boundary. Compare to max local clay contrast.
    k=int(round(r/np.sqrt(2)))
    h,w=c.shape
    o=np.s_[r:h-r,r:w-r];a=c[o];b=d[o]
    scores=[]
    mx=np.zeros_like(a)
    for u,v in [(0,r),(k,k),(r,0),(k,-k)]:
        p=np.s_[r+u:h-r+u,r+v:w-r+v];q=np.s_[r-u:h-r-u,r-v:w-r-v]
        scores.append(np.minimum(c[p],c[q])-a)
        mx=np.maximum(mx,np.maximum(abs(d[p]-b),abs(d[q]-b)))
    z=np.sort(np.array(scores),axis=0)
    score=z[1]+np.minimum(z[0],0)//2-mx
    return score,z[0],z[1],mx
def scan(name):
    p=A/'color'/(name+'.png');q=A/'clay'/(name+'.png')
    a=rgb(p);b=rgb(q)
    x0,y0,x1,y1=(210,1300,1230,2510) if name in FULL else (0,0,1344,1344)
    c=gray(a[y0:y1,x0:x1]);d=gray(b[y0:y1,x0:x1])
    points=[]
    for r in ([4,8] if name in FULL else [5,11,22]):
        sc,m0,m1,mx=rank(c,d,r)
        yy,xx=np.nonzero(sc>=8)
        for i in np.argsort(-sc[yy,xx])[:1200]:
            x,y=map(int,(xx[i]+x0+r+1,yy[i]+y0+r+1))
            if any((x-u['x'])**2+(y-u['y'])**2<r*r for u in points):continue
            z=(yy[i],xx[i])
            points.append(dict(x=x,y=y,r=r,rgb=a[y,x].tolist(),clay=b[y,x].tolist(),score=int(sc[z]),d0=int(m0[z]),d1=int(m1[z]),clay_max=int(mx[z])))
    return {'color':hashlib.sha256(p.read_bytes()).hexdigest(),'clay':hashlib.sha256(q.read_bytes()).hexdigest(),'window':[x0,y0,x1,y1],'points':sorted(points,key=lambda i:-i['score'])[:30]}
def proof():
    cases=[('sole',320,312),('coat',375,1121),('knees',750,189),('boots',176,189)]
    sheet=Image.new('RGB',(1250,214*len(cases)),(250,251,253));draw=ImageDraw.Draw(sheet)
    data={}
    for i,(name,x,y) in enumerate(cases):
        data[name]={}
        for j,(version,base,mode) in enumerate([('A02',A,'color'),('A02',A,'clay'),('C26B',C,'color'),('C26B',C,'clay')]):
            with Image.open(base/mode/(name+'.png')) as im:
                s=im.width/1344
                crop=im.crop(tuple(round(a*s) for a in [x-27,y-16,x+27,y+16])).resize((302,180),Image.Resampling.NEAREST)
                sheet.paste(crop,(j*312+4,i*214+23));draw.text((j*312+4,i*214+4),f'{version} {mode} {name} ({round(x*s)},{round(y*s)})','black',font_size=14)
                data[name][version+'_'+mode]=dict(x=round(x*s),y=round(y*s),rgb=im.getpixel((round(x*s),round(y*s))))
    sheet.save(D/'spots.png')
    return data
if __name__=='__main__':
    d={name:scan(name) for name in FULL+DETAIL}
    data=proof()
    (D/'scan.json').write_text(json.dumps({'samples':data,'views':d},indent=1)+'\n')
    for name,v in d.items():
        print(name,len(v['points']),[(i['x'],i['y'],i['score'],i['rgb']) for i in v['points'][:5]])
