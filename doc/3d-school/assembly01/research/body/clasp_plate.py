"""Plot measured polylines and optical visibility masks. No input render is composited."""
from pathlib import Path
from functools import lru_cache
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import json
P=Path(__file__).resolve().parent
R=json.loads((P/'clasp.json').read_text())
S=2
W,H=2360,1500
bg='#F4F6F9'
white='#FFFFFF'
ink='#222D42'
steel='#56677C'
rule='#D9E0E8'
teal='#187B79'
rose='#94344D'
hair='#503C4B'
lineink='#233749'
col={10:('#E1B98E','#9D7244'),17:('#F8D37F','#AD7627'),18:('#268885','#145F66'),15:('#CD5369','#973049'),16:('#CD5369','#973049')}
art=Image.new('RGB',(W*S,H*S),bg)
d=ImageDraw.Draw(art)

@lru_cache(None)
def font(size,bold):
    return ImageFont.truetype('/System/Library/Fonts/Hiragino Sans GB.ttc',size*S,index=2 if bold else 0)

def text(x,y,s,size=30,color=ink,bold=False,anchor='lm',draw=None):
    target=d if draw is None else draw
    f=font(size,bold)
    target.text((round(x*S),round(y*S)),s,font=f,fill=color,anchor=anchor)
def box(x,y,w,h,c,r=0):
    rect=(round(x*S),round(y*S),round((x+w)*S),round((y+h)*S))
    if r:d.rounded_rectangle(rect,round(r*S),fill=c)
    else:d.rectangle(rect,fill=c)
def line(x,y,u,v,color=rule,width=2):
    d.line([(round(x*S),round(y*S)),(round(u*S),round(v*S))],color,width=round(S*width))
def disc(x,y,r=5,color=ink):
    d.ellipse([round((x-r)*S),round((y-r)*S),round((x+r)*S),round((y+r)*S)],fill=color)
def section(name,x,y,w,h,xc,yc,k):
    cut=R['planes'][name]['contours']
    img=Image.new('RGB',(round(w*S),round(h*S)),'#F4F7F9')
    g=ImageDraw.Draw(img)
    def pos(a,b):
        return (x+w/2+(a-xc)*k,y+h/2+(b-yc)*k)
    for n in (10,17,15,16,18):
        for loop in cut.get(str(n),[]):
            xyz=np.array(loop)
            if name=='side': u,v=xyz[:,0],-xyz[:,2]
            else:u,v=xyz[:,1],xyz[:,0]
            points=[(round((w/2+(a-xc)*k)*S),round((h/2+(b-yc)*k)*S)) for a,b in zip(u,v)]
            g.polygon(points,fill=col[n][0])
            g.line(points+[points[0]],fill=col[n][1],width=2*S,joint='curve')
    art.paste(img,(x*S,y*S))
    return pos
def dashed(x,y,x2,y2):
    n=int(np.hypot(x2-x,y2)/25)
    for i in range(n):
        a=i/n;b=(i+.58)/n
        line(x+(x2-x)*a,y+(y2-y)*a,x+(x2-x)*b,y+(y2-y)*b,lineink,2)
def scale(x,y,w,t):
    line(x,y,x+w,y,ink,4)
    line(x,y-6,x,y+6,ink,3)
    line(x+w,y-6,x+w,y+6,ink,3)
    text(x+w+17,y,t,25,steel)
def maskplot(x,y,key):
    mask=np.load(P/f'{key}_projection.npz')['mask']
    pix=np.zeros((*mask.shape,3),dtype=np.uint8)
    for n,hexcol in enumerate([white,col[18][0],hair]):
        pix[mask==n]=tuple(bytes.fromhex(hexcol[1:]))
    w=round(124*mask.shape[1]/mask.shape[0])
    img=Image.fromarray(pix).resize((w*S,124*S),Image.Resampling.LANCZOS)
    art.paste(img,(x*S,y*S))
def key(x,y,c,s):
    box(x,y-11,23,23,c,4)
    text(x+35,y,s,27,steel)

# Heading
box(64,51,10,112,rose,4)
text(103,80,'胸扣与垂带的连接剖面',57,ink,True)
text(103,147,'保留 C26B 的背夹结构。折边跨过垂带根部，中央隔齿伸进两条带子之间。',32,steel)
text(2293,77,'A01   /   红魔校服',34,rose,True,'rm')
text(2293,142,'实际三角网格测量   ·   角色自身左右',26,steel,False,'rm')

# Left panel.
box(60,207,1020,925,white,20)
text(106,267,'A    右侧纵剖',39,ink,True)
text(1033,268,'Y = -0.00734 BU',27,steel,False,'rm')
p=section('side',126,340,888,659,.10565,-.83942,88000.)
def side_label(x,z,label,colour,sz=31):
    a,b=p(x,-z)
    text(a,b,label,sz,colour,True,'mm')
side_label(.10465,.84183,'扣背承托','#65401C',35)
side_label(.10895,.8411,'圆扣','#785017',35)
side_label(.10557,.839648,'背夹',white,30)
side_label(.10610,.83623,'右垂带',white,29)
yy=p(0,-.83710)[1]
dashed(126,yy,1014,yy)
text(99,yy,'B',28,ink,True,'mm')
text(1042,yy,'B',28,ink,True,'mm')
scale(128,1065,176,'0.002 BU')
text(1014,1065,'身体后方      →      身体前方',28,steel,False,'rm')

# Right panel, horizontal cut.
box(1110,207,1190,589,white,20)
text(1156,267,'B    带根横剖',39,ink,True)
text(2254,268,'Z = 0.83710 BU',27,steel,False,'rm')
p2=section('horizontal',1156,367,1098,315,0.,.10569,40100.)
xx=p2(-.00734,0)[0]
dashed(xx,367,xx,682)
text(xx,341,'A',25,ink,True,'mm')
text(xx,708,'A',25,ink,True,'mm')
xmid,ytip=p2(0,.10378)
line(xmid,368,xmid,ytip,teal,2)
disc(xmid,ytip,4,teal)
text(xmid,341,'中央隔齿',26,teal,True,'mm')
for u,label in [(-.0041,'右垂带'),(.0041,'左垂带')]:
    text(*p2(u,.10528),label,28,white,True,'mm')
text(*p2(0,.10865),'圆扣背面',27,'#785017',True,'mm')
text(1158,745,'角色右侧',27,steel)
text(2250,745,'角色左侧',27,steel,False,'rm')
scale(1582,745,160.4,'0.004 BU')

# Camera projections. The two small masks are computed directly from triangle depths.
box(1110,820,1190,312,white,20)
text(1156,879,'鬓发遮住的背夹投影',36,ink,True)
key(1946,879,hair,'遮挡')
key(2095,879,col[18][0],'可见')
for x,cam,label in [(1177,'claspR','右侧  ·  第 86 帧'),(1760,'claspL','左侧  ·  第 87 帧')]:
    maskplot(x,947,cam)
    text(x+136,972,label,27,steel)
    text(x+136,1045,f"{R['cameras'][cam][-1]['ratio']:.2%}",49,hair,True)
line(1698,943,1698,1080)

# Measured values.
box(60,1160,2240,272,white,20)
text(106,1215,'完整网格最短间距',35,ink,True)
text(2252,1215,'四组零件均保留微小间隙，无交叉，未焊接。',29,steel,False,'rm')
line(106,1261,2252,1261)
for i,(pair,label) in enumerate([('17-10','圆扣与承托'),('10-18','承托与背夹'),('18-15','背夹与右垂带'),('18-16','背夹与左垂带')]):
    x=135+i*544
    if i:line(x-45,1285,x-45,1400)
    text(x,1308,label,27,steel)
    text(x,1371,f"{R['pairs'][pair]['distance_BU']:.8f} BU",38,teal,True)
text(66,1464,'剖面采用分件示意色。遮挡比例以同一相机下、加入鬓发前可见的背夹投影面积为基准。',25,steel)
text(2294,1464,'A01   /   C26B',25,steel,False,'rm')
art.resize((W,H),Image.Resampling.LANCZOS).save(P/'clasp.png')
