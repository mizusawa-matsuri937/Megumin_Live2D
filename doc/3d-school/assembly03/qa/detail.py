"""Use full-resolution original PNGs. No changes to the renderer's files."""
from pathlib import Path
import json,sys,hashlib
from PIL import Image,ImageDraw,ImageFont
import numpy as np
Q=Path(__file__).resolve().parent;A=Q.parent;PRE=A.parent/'assembly02'
sys.path.insert(0,str(A/'research/lower'))
from check_render import measure
def img(f):return Image.open(f).convert('RGB')
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def pixels(p,x,y):
 arr=np.asarray(img(p))[y-2:y+3,x-2:x+3]
 return np.median(arr,axis=(0,1)).astype(int).tolist()
stats={}
for camera,pts in [('half_l90',[(767,1087),(767,1130),(717,1084)]),('locksL',[(1160,1083),(1045,1075),(1195,1235)]),('l120',[(673,526),(692,526),(684,542)])]:
 for ver,path in [('A02',PRE),('A03',A)]:
  p=path/'review/color'/(camera+'.png')
  stats[camera+'_'+ver]={'sha256':sha(p),'median_RGB_5x5':{f'{x},{y}':pixels(p,x,y) for x,y in pts}}
before=A/'research/boundary/before.png';now=A/'art/motif.png'
for label,f in [('A02',before),('A03',now)]:
 a=np.asarray(img(f));r={str(t):measure(a,t)[0] for t in [135,150,165]}
 stats['motif_'+label]={'sha256':sha(f),'edge_metrics':r}
 print(label,'motif',r['150'])
a2,a3=[stats['motif_'+v]['edge_metrics']['150']['chord_rms_px']for v in ['A02','A03']]
assert a3<a2
stats['motif_relative_RMS_drop']=1-a3/a2
stats['method']='5x5 median RGB centred on the indicated pixels, x,y from the top left. The orange edge uses the same physical region and subpixel measurements as research/lower/check_render.py, here on the reopened final project.'
(Q/'detail.json').write_text(json.dumps(stats,indent=2)+'\n')

# Group comparison. Both versions use the same crop in each column.
W,H=2160,1440
paper='#f5f7fb';navy='#1d3045';sub='#495e71';berry='#a03052';teal='#076f69'
sheet=Image.new('RGB',(W,H),paper); d=ImageDraw.Draw(sheet)
def text(x,y,t,n=32,col=navy,b=False,anc='lm'):
 font=ImageFont.truetype('/System/Library/Fonts/STHeiti '+('Medium' if b else 'Light')+'.ttc',n,index=1)
 d.text((x,y),t,fill=col,font=font,anchor=anc)
def put(f,x,y,w,h,rect=None):
 im=img(f)
 if rect:im=im.crop(rect)
 assert abs(im.width/im.height-w/h)<.001
 sheet.paste(im.resize((w,h),Image.Resampling.LANCZOS),(x,y))
d.rounded_rectangle((50,39,64,107),5,berry)
text(92,72,'校服局部精修',60,navy,True)
text(2104,75,'惠惠   /   红魔校服       A02  与  A03',34,sub,True,'rm')
d.line((50,137,2110,137),fill='#d2dce5',width=2)
for x,t in [(190,'左后 120°   ·   粉色翻领'),(900,'左肩   ·   黄色披肩'),(1584,'外套   ·   橙色菱纹')]:
 text(x,190,t,37,navy,True)
for i,ver in enumerate(['A02','A03']):
 c=berry if not i else teal
 y=236+i*524
 text(53,y+38,ver,51,c,True)
 text(53,y+92,'原版' if not i else '精修',32,c)
 put(A/('research/baseline' if not i else 'art')/'collar120.png',190,y,686,490)
 put((PRE if not i else A)/'review/color/locksL.png',900,y,660,490,(771,891,1431,1381))
 put(before if not i else now,1584,y,524,490,(78,281,602,771))
text(190,1305,'领面色斑消退，保留翻折下缘的窄影。',32,sub)
text(900,1305,'收去上方突起，保留下面的褶影。',32,sub)
text(1584,1305,'理顺局部起伏，保留布边。',32,sub)
d.line((50,1352,2110,1352),fill='#d2dce5',width=2)
text(52,1395,'Cycles 同机位实渲   /   每一列的新旧画幅和取景完全相同。各列放大倍率不同。',29,sub)
text(2103,1395,'A03     ·     材质检查',30,teal,True,'rm')
sheet.save(A/'art/edits.png')

