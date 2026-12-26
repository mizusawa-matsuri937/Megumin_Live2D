"""Compare 120° Cycles PNGs and their numerical profiles. No source PNG is changed.

python3 -B check.py --require-final
python3 -B board.py
For a local preflight, python3 -B board.py --candidate trial1 or trial2.
"""
import argparse
import hashlib
import json
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw,ImageFont
from check import A,Q,lum

W,H=2304,1620
paper='#f4f7fa';navy='#152d40';secondary='#4d6577';rule='#cfdae3'
berry='#a53556';teal='#006f67';border='#d1dbe2'
def font(size,heavy):
 p=Path('/System/Library/Fonts')/('STHeiti Medium.ttc' if heavy else 'STHeiti Light.ttc')
 return ImageFont.truetype(str(p),size,index=1)

def main(candidate):
 result=json.loads((Q/'report.json').read_text())['results']
 choice='final' if candidate is None else candidate
 a,b=result['baseline'],result[choice]
 label='A03' if candidate is None else ('候选一' if candidate=='trial1' else '候选二')
 img=Image.new('RGB',(W,H),paper)
 d=ImageDraw.Draw(img)
 def txt(x,y,s,size=32,color=navy,bold=False,anchor='lm'):
  d.text((x,y),s,fill=color,font=font(size,bold),anchor=anchor)
 def rule_at(y,x1=62,x2=W-62):
  d.line([(x1,y),(x2,y)],width=2,fill=rule)
 d.rounded_rectangle((62,45,77,111),6,fill=berry)
 txt(106,76,'翻领色阶与接触阴影',64,navy,True)
 txt(W-282,79,'惠惠   /   红魔校服',36,secondary,True,'rm')
 txt(W-62,76,label,51,teal,True,'rm')
 rule_at(143)
 profiles=[]
 y0=228; pw=1071;ph=765
 for x0,r,title,col in [(62,a,'A02    原翻领',berry),(W-62-pw,b,label+'    翻领调整',teal)]:
  txt(x0,185,title,39,col,True)
  txt(x0+pw,185,'左后 120°   ·   Cycles 材质实渲',30,secondary,False,'rm')
  path=A/r['image']
  assert hashlib.sha256(path.read_bytes()).hexdigest()==r['sha256']
  with Image.open(path) as raw:
   rgb=raw.convert('RGB')
   img.paste(rgb.resize((pw,ph),Image.Resampling.LANCZOS),(x0,y0))
   data=np.asarray(rgb)
  # Mark the sampled scanline in each panel margin, leaving the render untouched.
  yp=y0+round(ph*675/1400)
  d.polygon([(x0-16,yp-9),(x0-16,yp+9),(x0-4,yp)],fill=col)
  d.polygon([(x0+pw+16,yp-9),(x0+pw+16,yp+9),(x0+pw+4,yp)],fill=col)
  v=data.shape[1]/1960
  profiles.append(lum(data[round(670*v):round(681*v)].astype(float)).mean(axis=0))
 rule_at(1027)
 txt(62,1080,'横穿色斑的亮度曲线',37,navy,True)
 xstart=150;xend=1112;yb=1436;yt=1165
 def yp(l):return yb-(l-100)*(yb-yt)/110
 def xp(x):return xstart+(x-900)*(xend-xstart)/700
 for lev in [100,125,150,175,200]:
  y=yp(lev); d.line([(xstart,y),(xend,y)],fill=rule,width=2);txt(xstart-16,y,str(lev),25,secondary,False,'rm')
 for u in [900,1000,1100,1200,1300,1400,1500,1600]:
  x=xp(u);txt(x,yb+34,str(u),25,secondary,False,'mm')
 for j,(vals,col,title) in enumerate(zip(profiles,[berry,teal],['A02',label])):
  x=724+185*j;d.line([(x,1080),(x+57,1080)],width=7,fill=col)
  txt(x+68,1080,title,31,col,True)
  v=len(vals)/1960
  line=[(xp((i+.5)/v),yp(float(vals[i])))for i in range(round(900*v),round(1600*v))]
  d.line(line,width=5,fill=col)
 d.line([(1152,1058),(1152,1488)],fill=rule,width=2)
 txt(1196,1080,'局部亮度差',37,navy,True)
 txt(1970,1080,'A02',35,berry,True,'rm')
 txt(W-64,1080,label,35,teal,True,'rm')
 right=[('main_band','上缘色斑与下方粉布'),('front_tongue','前侧色斑与下方粉布'),('rear_tongue','后侧色斑与下方粉布'),('seam_to_shirt','领下接触暗部与下方衣身')]
 for i,(key,title) in enumerate(right):
  yy=1173+86*i
  rule_at(yy-43,1196)
  txt(1196,yy,title,33)
  txt(1970,yy,f"{a['luma_deltas'][key]:.2f}",36,berry,True,'rm')
  txt(W-64,yy,f"{b['luma_deltas'][key]:.2f}",36,teal,True,'rm')
 rule_at(1510)
 txt(62,1550,"曲线沿三角标记处取 11 行均值，横轴为原图像素。纵轴为 sRGB 加权亮度，范围 0–255。",28,secondary)
 txt(62,1590,"表格按相同布料位置取亮度中位数。前三行检查粉色面料的异常色差，末行核对领口下方原有的接触阴影。",28,secondary)
 path=Q/('inspection.png' if candidate is None else candidate+'_check.png')
 img.save(path)
 print(path)
if __name__=='__main__':
 parser=argparse.ArgumentParser()
 parser.add_argument('--candidate',choices=['trial1','trial2'])
 main(parser.parse_args().candidate)
