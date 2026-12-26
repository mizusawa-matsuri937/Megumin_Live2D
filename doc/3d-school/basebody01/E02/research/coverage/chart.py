"""Technical chart projected from actual garment triangles and E02 face flags.
No render, clothing image or source picture is loaded."""
from pathlib import Path
import functools,json,sys,runpy
import numpy as np
from PIL import Image,ImageDraw,ImageFont
here=Path(__file__).resolve().parent
E=here.parents[1];E1=E.parent/'E01'
api=runpy.run_path(str(E/'src/coverage.py'))
sgn=1 if 'small' in sys.argv else 2
INK='#1c2f44'; WINE='#9a3556';TEAL='#146e6c';ACCENT='#d9efeb';BLUE='#335875'
FABRIC='#d7e5ec';SOFT='#526b80';GOLD='#a76a27'; PAPER='#fbfcfe';CARD='#f0f5f8'
RULE='#d3dfe7';BONE='#f9efdd'
W,H=1900,1470
out=Image.new('RGB',(W*sgn,H*sgn),PAPER)
draw=ImageDraw.Draw(out)
@functools.lru_cache(None)
def font(px,bold):return ImageFont.truetype('/System/Library/Fonts/Hiragino Sans GB.ttc',px*sgn,index=2 if bold else 0)
def text(x,y,t,size=22,col=INK,bold=False,align='m'):
    draw.text((round(x*sgn),round(y*sgn)),str(t),font=font(size,bold),fill=col,anchor=align+'m')
def line(points,c,w=2):
    draw.line([tuple(p) for p in np.rint(np.asarray(points)*sgn).astype(int)],fill=c,width=round(w*sgn),joint='curve')
def rect(x,y,w,h,color,r=0):
    draw.rounded_rectangle((x*sgn,y*sgn,(x+w)*sgn,(y+h)*sgn),int(r*sgn),fill=color)
def tris(vertices,faces,color):
    v=[tuple(p) for p in np.rint(vertices*sgn).astype(np.int32).tolist()]
    for a,b,c in faces.tolist():draw.polygon((v[a],v[b],v[c]),fill=color)
def ring(project,name):
    for k in O.files:
        if k==name or k.startswith(name+'.') and not k.endswith(('.first','.second')):
            pts=project(O[k]);line(np.vstack([pts,pts[0]]),GOLD,2)
def visible(proj,vertices,faces,col=TEAL):
    ix,inv=np.unique(faces,return_inverse=True)
    tris(proj(vertices[ix]),inv.reshape(-1,3),col)
M=json.loads((here/'master.json').read_text())
A=json.loads((here/'integrated.json').read_text())
O=np.load(here/'edges.npz')
body=np.load(E/'work/master.npz')
V,F,R,P=[body[k] for k in ('V','F','region','parent')]
cover,guard=api['from_arrays'](V,F,R,P,True)
support=np.load(E1/'work/support_K.npz')
shoes=np.load(E1/'research/shoes/testmesh.npz')
glove=np.load(E1/'work/hand.npz')
rect(0,0,W,9,WINE)
text(56,66,'衣物开口与静态遮挡',44,INK,True,'l')
text(58,119,'按真实衣层投影    /    各件先保护开口，再合并候选面    /    标记保留在完整母体上',24,SOFT,False,'l')
text(1845,63,'MEGUMIN    /    E02',24,WINE,True,'r')
text(1845,113,'静止 A-Pose    ·    8 个可选部件',21,SOFT,False,'r')
line([(56,157),(1843,157)],RULE)
for x,title,cap in [(343,'练习衫与短裤 · 背面','领口、下摆、袖口、腰头和裤脚'),(950,'左侧 G02 · 手背','五个露指口与连腕的手背开口'),(1557,'左侧运动鞋与袜筒','低帮鞋口与短袜筒两端')]:
    rect(x-287,190,574,760,CARD,20)
    text(x,238,title,30,INK,True);text(x,287,cap,21,SOFT)
    line([(x-245,855),(x+245,855)],RULE)
for k,zc,yy in [('shirt',.926,338),('shorts',.735,605)]:
    def view(v):
        return np.stack([-v[:,1]*1030+343,yy+(zc-v[:,2])*1030-(v[:,0]-.033)*150],axis=-1)
    tris(view(support[k+'_v']),support[k+'_f'],FABRIC)
    visible(view,V,F[(cover&api['BITS'][k])>0])
    ring(view,k)
text(343,900,'两件共 7 个开口，候选 480 面',22,BLUE,True)
def hand_native(v):return np.stack([950-1040*v[:,1],339+(0.664-v[:,2])*1040],axis=1)
def hand_world(v):
    T=np.linalg.inv(glove['LG'].astype(float));return hand_native(v@T[:3,:3].T+T[:3,3])
# Orthographic silhouette, then the whole eligible patch seen through the object.
# Draw in batches to bound the Python list footprint.
pv=hand_native(glove['G'])
points=[tuple(p) for p in np.rint(pv*sgn).astype(np.int32).tolist()]
gf=glove['GF']
for j in range(0,len(gf),100000):
    for a,b,c in gf[j:j+100000].tolist():draw.polygon((points[a],points[b],points[c]),fill=FABRIC)
visible(hand_world,V,F[(cover&64)>0])
ring(hand_world,'glove.L')
text(950,900,'两手共 12 个开口，五指全保护',22,BLUE,True)
def side(v):return np.stack([1557-(v[:,0]-.050)*3230,821-v[:,2]*3230+(v[:,1]-.0667)*551],axis=1)
for k,c in [('L_Ankle1',FABRIC),('L_Last2','#c1d5e0')]:
    tris(side(shoes[k+'_v']),shoes[k+'_f'],c)
visible(side,V,F[(cover&16)>0])
ring(side,'sock.L');ring(side,'shoe.L')
text(1557,900,'两脚共 6 个开口，袜筒全保护',22,BLUE,True)
for x,c,label in [(68,FABRIC,'衣片范围'),(290,GOLD,'实测开口'),(516,TEAL,'候选遮挡面')]:
    rect(x,984,32,13,c,2);text(x+46,991,label,21,BLUE,False,'l')
text(1843,991,'图中叠加显示衣内身体面。左右独立测量，各视图分别放大。',20,SOFT,False,'r')
line([(56,1030),(1843,1030)],RULE)
text(60,1078,'可逆开关',28,INK,True,'l')
text(251,1079,'母体共 7,677,658 个面    /    表内统计显示副本可隐藏的面数',21,SOFT,False,'l')
text(1843,1078,'182 个视角  ×  8 件    ·    未检出候选面外露',22,TEAL,True,'r')
entries=[('全部关闭',0),('上衣与短裤',3),('加鞋袜',63),('加左手套',127),('再加右手套',255),('恢复原状',0)]
for i,(name,bits) in enumerate(entries):
    x=60+i*302
    count=M['combinations'][str(bits)]
    rect(x,1123,269,205,ACCENT if bits==255 else CARD,14)
    text(x+22,1164,name,23,INK,True,'l')
    text(x+22,1222,f'{count:,}',34,TEAL if bits else WINE,True,'l')
    rect(x+22,1260,224,9,'#c5d5df',3)
    if count:rect(x+22,1260,max(4,round(224*count/32117)),9,TEAL,2)
    text(x+22,1296,f'衣物位  {bits}',18,SOFT,False,'l')
rect(59,1362,1783,73,BONE,12)
text(87,1399,'独立袜筒存在可见通道，因此不单独遮挡。接缝、开口和衣缘保留，检查图与正式渲染均不删面。',23,INK,True,'l')
if 'small' in sys.argv:
    from io import BytesIO
    import base64
    b=BytesIO();out.save(b,format='PNG');print(base64.b64encode(b.getvalue()).decode())
else:
    out.save(here/'coverage.png')
