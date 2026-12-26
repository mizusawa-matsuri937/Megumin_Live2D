"""Inspection only. Create camera-calibrated comparison contact sheets from immutable render files."""
from pathlib import Path
import json,numpy as np
from PIL import Image, ImageDraw, ImageFont
Q=Path(__file__).resolve().parent
A=Q.parents[2]
C=A/'body01/stageC2-6b'
B=A/'assembly02'
P=A/'assembly03'
def read(path):
 return json.loads(path.read_text())
c26cams=read(B/'records/C26B.json')['shots']
old={s['id']:s for s in read(B/'records/shots.json')}
for k,v in zip(['front','r45','r90','r135','back','l135','l90','l45'],c26cams.values()):
 old['c26_'+k]=dict(m=v['m'],w=1120,h=2000,scale=v['ortho_scale'])
def camera(s):
 a=old[s]; m=np.asarray(a['m'])
 return np.array([a['w'],a['h']])/2,m[:3,3],m[:3,:3],max(a['w'],a['h'])/a['scale']
def project(s,pos):
 wh,c,o,scale=camera(s)
 return np.asarray((pos-c)@o)[:2]*[scale,-scale]+wh
def src(s,t='color',a=B):
 d=C if s.startswith('c26_') else a
 return d/'review'/t/(s.split('c26_')[-1]+'.png')
def crop(s,center=(.034,.025,.9395),a=B,pw=420,ph=210,width=.080,t='color'):
 c=project(s,center)
 ww=np.array([pw,ph])*camera(s)[3]*width/pw
 with Image.open(src(s,t,a)) as im:
  return im.convert('RGB').transform((pw,ph),Image.Transform.EXTENT,(*list(c-ww/2),*list(c+ww/2)),Image.Resampling.BICUBIC)
def compare(samples,name='pairs.png',w=360,h=192):
 grid=Image.new('RGB',(w*len(samples[0]),(h+24)*len(samples)),(238,242,244));draw=ImageDraw.Draw(grid)
 for i,row in enumerate(samples):
  for j,(s,t) in enumerate(row):
   m=.025 if 'l' in s or s.endswith('L') or s=='back' else -.025
   p=(w*j,(h+24)*i)
   grid.paste(crop(s,(.034,m,.9395),pw=w,ph=h,t=t),p)
   draw.text((p[0]+5,p[1]+h+4),s+' / '+t,fill='#102738',font=ImageFont.truetype('/System/Library/Fonts/Monaco.ttf',14))
 grid.save(Q/name)
if __name__=='__main__':
 compare([[(s,'color'),(s,'clay'),(z,'color'),(z,'clay')] for s,z in [('l90','c26_l90'),('l135','c26_l135'),('r90','c26_r90'),('r135','c26_r135')]])
 compare([[(s,'color'),(s,'clay'),(z,'color'),(z,'clay')]for s,z in [('l120','r120'),('rearL','rearR'),('neckL','neckR'),('napeL','napeR')]],'near.png')
