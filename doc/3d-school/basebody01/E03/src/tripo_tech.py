"""Orthographic engineering plates from reopened Tripo geometry and bones."""
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
import numpy as np,json
P=Path(__file__).resolve().parents[1];W=P/'work';A=P/'art'/'rig';A.mkdir(exist_ok=True)
zh=lambda n:ImageFont.truetype('/System/Library/Fonts/STHeiti Medium.ttc',n)
en=lambda n:ImageFont.truetype('/System/Library/Fonts/HelveticaNeue.ttc',n)
s=json.loads((P/'tripo/samples.json').read_text())
for row in s:
 key=row['id'];d=np.load(W/(key+'-native.npz'));v=d['v'];f=d['f'];lines=d['points'];names=d['names']
 img=Image.new('RGB',(1600,1640),'#eef2f5');draw=ImageDraw.Draw(img)
 draw.text((70,59),'TRIPO   /   MIXAMO     +     '+key,fill='#226566',font=en(30))
 draw.text((65,111),row['title']+'    ·    关节与网格',fill='#1a3142',font=zh(49))
 draw.text((1535,128),row['take'].upper()+'   /   '+str(row['sample']).zfill(3),fill='#526a75',font=en(28),anchor='ra')
 draw.line((65,200,1535,200),fill='#b5c5cb',width=2)
 for j in [0,1]:
  ang=np.deg2rad(-65*j)
  x=np.array([np.cos(ang),np.sin(ang),0])
  y=np.array([-np.sin(ang),np.cos(ang),0])
  px=v@y;scale=min(865,655/np.ptp(px))
  def xy(v):
   return np.column_stack((435+727*j+scale*(v@y-(px.max()+px.min())/2),1440-v[:,2]*scale)).astype('i')
  draw.text((73+727*j,235),['01   正视 / 骨架','02   右斜 65° / 三角面'][j],fill='#406071',font=zh(26))
  draw.line((79+727*j,1425,789+727*j,1425),fill='#aebdc4',width=2)
  pp=xy(v);pol=pp[f].reshape(-1,6)
  tri=v[f];normal=np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0]);normal/=np.maximum(1e-10,np.linalg.norm(normal,axis=1))[:,None]
  light=np.clip(normal@(x*.6+np.array([0,0,.56])-y*.34),0,1)
  colors=(np.array([145,165,180])+light[:,None]*[58,51,44]).astype('i').tolist()
  for i in np.argsort(tri.mean(1)@x):
   draw.polygon(pol[i].tolist(),fill=tuple(colors[i]),outline='#667f8e' if j else None)
  if not j:
   for n,line in zip(names,lines):
    a,b=xy(line);a=tuple(a);b=tuple(b)
    col='#ae3149' if 'Right' in n else '#006064' if 'Left' in n else '#25354d'
    width=3 if 'Hand'in n else 6
    draw.line([a,b],fill=col,width=width)
    draw.circle(a,width+1,fill='#fffcf3',outline=col,width=2)
 draw.line((65,1495,1535,1495),fill='#b5c5cb',width=2)
 draw.text((70,1535),'P2.0    /    11,316 VERTICES     /    65 BONES',font=en(24),fill='#365467')
 draw.text((1535,1535),'原始 FBX 的 Blender 求值投影    ·    工程辅助图',font=zh(24),anchor='ra',fill='#365467')
 img.save(A/(key+'.png'),compress_level=3)
