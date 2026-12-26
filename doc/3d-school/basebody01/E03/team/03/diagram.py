"""Pillow and SVG for engineering diagrams. Replays output of sections.py."""
import html
from PIL import Image,ImageFont,ImageDraw
import neck
from neck import *
HERE=Path(__file__).resolve().parent
W,H,S=2048,1440,2
paper='#FFFFFF'; ink='#232635'; dim='#626371'; rule='#DDDDE5'
red='#96304A';blue='#305B8F';teal='#126660';gold='#B0751F'
colors=(blue,gold,teal,red)
canvas=Image.new('RGB',(W*S,H*S),paper)
draw=ImageDraw.Draw(canvas)
svg=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}"><rect width="{W}" height="{H}" fill="white"/>']
def pt(x,y):return (round(x*S),round(y*S))
def line(P,c=dim,w=2):
    draw.line([pt(*p) for p in P],fill=c,width=round(S*w),joint='curve')
    svg.append('<polyline points="'+' '.join(f'{x:.2f},{y:.2f}'for x,y in P)+f'" fill="none" stroke="{c}" stroke-width="{w}" stroke-linejoin="round" stroke-linecap="round"/>')
def dot(x,y,r,c):
    draw.ellipse([pt(x-r,y-r),pt(x+r,y+r)],fill=c)
    svg.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="{c}"/>')
def text(x,y,s,size=24,c=ink,mode='plain',a='start'):
    mono=mode=='mono'
    p='/System/Library/Fonts/'+('Monaco.ttf' if mono else 'STHeiti Medium.ttc' if mode=='bold' else 'STHeiti Light.ttc')
    f=ImageFont.truetype(p,size*S,index=0 if mono else 1)
    draw.text(pt(x,y),s,anchor={'start':'ls','middle':'ms','end':'rs'}[a],font=f,fill=c)
    family='Monaco,SFMono-Regular,monospace' if mono else 'PingFang SC,Heiti SC,sans-serif'
    svg.append(f'<text x="{x:.1f}" y="{y:.1f}" text-anchor="{a}" fill="{c}" font-family="{family}" font-weight="{500 if mode=="bold" else 400}" font-size="{size}">{html.escape(s)}</text>')
def segs(p,c,w):
    d=[]
    for (x,y),(u,v) in p:
        draw.line([pt(x,y),pt(u,v)],fill=c,width=round(S*w))
        d.append(f'M{x:.2f} {y:.2f}L{u:.2f} {v:.2f}')
    svg.append(f'<path d="{"".join(d)}" fill="none" stroke="{c}" stroke-width="{w}" stroke-linecap="round"/>')
def segment_box(q,mn,mx):
    a=q[:,0].copy()
    r=q[:,1]-a
    s=np.maximum(1.e-18,np.abs(r))*np.where(r<0,-1.,1.)
    x,y=(mn-a)/s,(mx-a)/s
    lo=np.maximum(0,np.minimum(x,y).max(1))
    hi=np.minimum(1,np.maximum(x,y).min(1))
    return np.stack([a+lo[:,None]*r,a+hi[:,None]*r],1)[lo<=hi]
T=json.loads((HERE/'head-trials.json').read_text())
qa=T['poses']
sil=json.loads((HERE/'silhouette.json').read_text())
yaw=qa['0_0_45']['locks']['L']
data=np.load(HERE/'sections.npz')
text(68,92,'颈部权重与鬓发避碰',50,ink,'bold')
text(1978,86,'E03  /  03     N01    ·    FK    ·    DQ',25,red,'mono','end')
line([(68,135),(1980,135)],rule)
text(68,211,'01   颈根至颅底的权重过渡',30,red,'bold')
text(68,260,'沿 Z 轴取样，轴线位于 X = 0.038 BU、Y = 0。',22,dim)
x0,x1=169,665
z0,z1=.897,.970
y0,y1=946,354
x=lambda a:x0+a*(x1-x0)
y=lambda z:y0+(z-z0)/(z1-z0)*(y1-y0)
for a in np.linspace(0,1,5):
    line([(x(a),y0),(x(a),y1)],'#EDEDF2',1.5)
    text(x(a),y0+42,f'{100*a:.0f}%',19,dim,'mono','middle')
for z in np.arange(900.,970.1,10):
    line([(x0,y(z/1000)),(x1,y(z/1000))],'#EDEDF2',1.5)
    text(148,y(z/1000)+7,f'{z/1000:.3f}',19,dim,'mono','end')
text(88,328,'Z / BU',19,dim,'mono')
z=np.linspace(z0,z1,350)
p=np.stack([np.full(len(z),.038),np.zeros(len(z)),z],axis=1)
w=weights(p)
for i,(name,a) in enumerate(w.items()):
    dot(78+157*i,300,7,colors[i])
    text(94+157*i,307,['上胸','下颈','上颈','头部'][i],22,ink)
    line(list(zip(x(a),y(z))),colors[i],4)
line([(x0,y(.956)),(x1,y(.956))],red,1.5)
text(x0+28,y(.956)-17,'Z ≥ 0.956  颈顶随头',22,red,'bold')
line([(727,174),(727,1012)],rule)
text(775,211,'02   左转 45° 时的左肩水平截面',30,red,'bold')
text(775,260,'Z = 0.911 BU，俯视。两图使用同一截面和尺度，+X 向前，+Y 为角色左侧。',22,dim)
for i,(c,n) in enumerate([(blue,'短袖内外层'),('#8F929E','身体轮廓'),(red,'刚性鬓发'),(teal,'双段骨鬓发')]):
    dot(785+244*i,300,7,c);text(802+244*i,307,n,22,ink)
for j,(kind,name,col) in enumerate([('rigid','A    整束跟随头骨',red),('bent','B    发根与发尾分担转动',teal)]):
    x0=775+j*623
    yy0=894
    mn=np.array([-.013,.006]);mx=np.array([.089,.121])
    scale=5000.
    def to(q):return (q[...,::-1]-mn[::-1])*[scale,-scale]+[x0,yy0]
    text(x0,356,name,24,col,'bold')
    for k in range(1,13):
        line([to(np.array([mn[0],k*.010])),to(np.array([mx[0],k*.010]))],'#F1F1F5',1.5)
    for k in range(-1,9):
        line([to(np.array([k*.010,mn[1]])),to(np.array([k*.010,mx[1]]))],'#F1F1F5',1.5)
    for key,color,width in [('body','#8F929E',2.2),('shirt',blue,3.2),(kind,col,5)]:
        segs(to(segment_box(data[key],mn,mx)),color,width)
    text(x0,937,'+X ↑    +Y →',19,dim)
    text(x0+575,937,'每格 0.010 BU',19,dim,'plain','end')
    d=yaw['shirt' if j else 'rigid_shirt']
    text(x0,993,f"{d['contacts']:,} 对相交      最近距离 {d['distance_BU']:.6f} BU",23,col,'bold')
line([(68,1034),(1980,1034)],rule)
text(68,1105,'03   运动幅度与保护范围',30,red,'bold')
stats=[('19 条路径',f'{len(qa)} 个不同姿态样本'),('1,324 段','各样本均保持单一内接环'),
       (f"{min(t['neck_detail']['collar_gap']['distance_BU'] for t in qa.values()):.6f} BU",'颈部至衣领最小间距'),
       (f"{max(t['r120']['peak_turn_deg'] for t in sil.values()):.2f}°",'右后 120° 水平截面转角峰值')]
for i,(value,label) in enumerate(stats):
    x0=68+i*482
    text(x0,1198,value,35,teal,'bold')
    text(x0,1243,label,23,dim)
text(68,1317,'双段骨减少了肩部穿插。举臂达到 160° 的另组压力试验仍出现短后发与衣袖接触，不列为可用常规姿态。',23,ink)
line([(68,1360),(1980,1360)],rule)
text(68,1408,'工程辅助图    /    N01 实际三角网格的局部双四元数试算。右图数值为左鬓与整件上衣的三维测量，截面显示局部轮廓。',20,dim)
text(1978,1408,'head-trials + silhouette',20,red,'mono','end')
svg.append('</svg>')
(HERE/'neck-study.svg').write_text('\n'.join(svg)+'\n')
canvas.resize((W,H),Image.Resampling.LANCZOS).save(HERE/'neck-study.png')
canvas.resize((1024,720),Image.Resampling.LANCZOS).save(HERE/'diagram-check.png')
