"""Diagnostic vector and lossless raster plots of measured E01 surfaces.

Coordinates are computed directly from world-space polygons and intersections.
No photos, textures, character renders or other imagery enter the program.
"""
from functools import lru_cache
from html import escape
from pathlib import Path
import json,sys
import numpy as np
from PIL import Image,ImageDraw,ImageFont

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/'src'))
import neck,hair_check
E=neck.ROOT
variant=sys.argv[1] if len(sys.argv)>1 else 'K'
assert variant in ('K','S')
s=np.load(HERE/'socket_tangent.npz')
h,t=s['V'].astype('d'),s['F']
b=np.load(E/f'work/support_{variant}.npz')
v,f=b['body_v'],b['body_f']
f=f[v[f,2].max(1)>.918]
lib=hair_check._geom()
upper,lower=lib.Mesh(h,t),lib.Mesh(v,f)
contact,pairs=upper.check(lower,overlap_only=True,contact_cap=50000)
i,j=pairs[:,:2].astype(int).T
x,y=h[t[i]],v[f[j]]
seam=hair_check._seam(x,y)
assert len(pairs)==contact['contacts'] and seam['single_loop']
A=hair_check._cross_edges(x,y)
B=hair_check._cross_edges(y,x)
Q=np.concatenate([A[1],B[1]],axis=0)
Z0,Z1=Q[:,2].min(),Q[:,2].max()
cz=Q[:,2].mean()
def contour(pts):
    d=pts[:,:2]-(pts[:,:2].max(0)+pts[:,:2].min(0))/2
    return pts[np.argsort(neck.ang(d)),:2]
topring=contour(neck.section(h,t,.95))
basering=contour(neck.section(v,f,.924))
joinring=contour(Q)
def extents(verts,tris,levels):
    lo=verts[tris,2].min(1)
    hi=verts[tris,2].max(1)
    out=[]
    for z in levels:
        xy=neck.section(verts,tris[(hi>z)&(lo<=z)],z)
        out.append([z,xy[:,0].min(),xy[:,0].max()])
    return np.array(out)
lo=extents(v,f,np.linspace(.918,cz,300))
hi=extents(h,t,np.linspace(cz,h[:,2].max()-1.e-7,800))
spots=extents(h,t,[.94,.95,.96])
cen=spots[:,1:].mean(1)
tilt=np.degrees(np.arctan2(cen[2]-cen[0],.02))
stats=json.loads((HERE/'independent_tangent.json').read_text())
assert stats['loops']['points']==seam['points']
W,H=2160,1440
S=2
ivory='#F7F7FA';ink='#232638';muted='#585E70';rule='#DADBE3';soft='#EAECF1'
teal='#116C68';berry='#962F4A';gold='#A6691B';goldbg='#F7EAD1';white='#FFFFFF'
svg=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">',
     '<title>惠惠 · E01 颈部测量与上颈接口</title>',
     '<style>text{font-family:"PingFang SC","STHeiti","Microsoft YaHei",sans-serif}</style>']
im=Image.new('RGB',(W*S,H*S),ivory)
pen=ImageDraw.Draw(im)
def box(x,y,w,h,col):
    pen.rectangle((round(x*S),round(y*S),round((x+w)*S),round((y+h)*S)),fill=col)
    svg.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" fill="{col}"/>')
def path(xy,col,w=2,fill=None,close=False):
    k=[tuple(p) for p in xy]
    if close:k.append(k[0])
    aa=[(round(x*S),round(y*S)) for x,y in k]
    if fill:pen.polygon(aa,fill=fill)
    pen.line(aa,fill=col,width=w*S,joint='curve')
    ss=' '.join(f'{x:.2f},{y:.2f}' for x,y in k)
    svg.append(f'<polyline points="{ss}" stroke="{col}" stroke-width="{w}" stroke-linecap="round" stroke-linejoin="round" fill="{fill or "none"}"/>')
def line(x,y,r,s,col=rule,w=2):
    path([(x,y),(r,s)],col,w)
def dot(x,y,r,col):
    pen.ellipse(tuple(round(k*S) for k in [x-r,y-r,x+r,y+r]),fill=col)
    svg.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{r}" fill="{col}"/>')
@lru_cache(None)
def font(n,b):
    return ImageFont.truetype('/System/Library/Fonts/STHeiti '+('Medium' if b else 'Light')+'.ttc',n*S)
def label(x,y,t,n=26,col=ink,b=False,anchor='start'):
    ff=font(n,b)
    a={'start':'ls','middle':'ms','end':'rs'}[anchor]
    pen.text((round(x*S),round(y*S)),t,fill=col,font=ff,anchor=a)
    svg.append(f'<text x="{x:.2f}" y="{y:.2f}" font-size="{n}" font-weight="{600 if b else 400}" fill="{col}" text-anchor="{anchor}">{escape(t)}</text>')

box(0,0,W,H,ivory)
box(66,57,9,112,berry)
label(104,87,'惠惠   /   标准身体     E01     ·     颈部接口',30,berry,True)
label(101,161,'上颈沿用 A03，颈根衔接新肩线',54,ink,True)
label(2094,90,f'三维测量    /    {variant}    /    静止 A-Pose',28,muted,True,'end')
label(2094,156,'世界坐标    +X 朝前     +Y 朝左     +Z 朝上     ·     单位 BU',27,muted,False,'end')
box(66,224,1020,1072,white);box(1110,224,984,1072,white)
label(108,287,'右侧轮廓',36,ink,True)
label(1040,285,'上颈中线前倾  %.2f°'%tilt,29,berry,True,'end')
label(108,334,'在 Z=0.940 和 0.960 两层取前后轮廓中点，计算中线相对竖直的夹角。',24,muted)
L=lambda x:247+(x-.000)*10400
U=lambda z:394+(.992-z)*10400
for n in range(8):
 x=.01*n
 line(L(x),U(.992),L(x),U(.918),soft,2)
 label(L(x),U(.918)+45,f'{x:.2f}',23,muted,False,'middle')
for n in range(8):
 z=.92+.01*n
 line(L(0),U(z),L(.07),U(z),soft,2)
 label(L(0)-25,U(z)+8,f'{z:.3f}',23,muted,False,'end')
label(121,400,'Z',26,muted,True)
label(1027,U(.918)+45,'X',26,muted,True)
def boundary(arr):
    return [(L(x),U(z)) for z,x,_ in arr]+[(L(x),U(z)) for z,_,x in arr[::-1]]
path(boundary(hi),berry,5,'#FBF1F3',True)
path(boundary(lo),teal,5,'#ECF6F5',True)
box(L(.01785),U(Z1),L(.06515)-L(.01785),U(Z0)-U(Z1),gold)
line(L(topring[:,0].min()),U(.95),L(topring[:,0].max()),U(.95),berry,2)
line(L(basering[:,0].min()),U(.924),L(basering[:,0].max()),U(.924),teal,2)
line(L(cen[0]),U(.94),L(cen[0]),U(.96),muted,2)
line(L(cen[0]),U(.94),L(cen[2]),U(.96),ink,5)
for k in [0,2]:
    dot(L(cen[k]),U(spots[k,0]),8,ink)
label(L(cen[2])+16,U(.96)+9,'0.960',25,ink,True)
label(L(cen[0])-14,U(.94)+9,'0.940',25,ink,True,'end')
label(L(.032),U(.978),'A03',29,berry,True)
label(L(.030),U(.927),'E01',29,teal,True)
label(L(.018)-13,U(cz)+7,'内接',23,gold,True,'end')
label(109,1264,'后颈',24,muted)
label(1042,1264,'朝前  →',24,muted,False,'end')
label(1152,287,'俯视截面',36,ink,True)
label(2050,285,'衣领和鬓发未参与轮廓计算',25,muted,False,'end')
label(1152,334,'上颈与颈根按高度取样，金色为真实接合线在 XY 面的投影。',24,muted)
R=lambda x:1592+(x-.037)*7680
T=lambda y:652-y*7680
X=lambda p:[(R(x),T(y)) for x,y in p]
for n in range(8):
 x=.01*n
 line(R(x),T(.035),R(x),T(-.035),soft,2)
for n in range(-3,4):
 y=.01*n
 line(R(0),T(y),R(.07),T(y),soft,2)
path(X(basering),teal,5,None,True)
path(X(joinring),gold,5,None,True)
path(X(topring),berry,5,None,True)
line(R(0),T(0),R(.07),T(0),muted,2)
label(R(.07)+19,T(0)+9,'+X',27,muted,True)
label(R(.037),T(.035)-6,'+Y',25,muted,True,'middle')
a=R(basering[:,0].min())
line(a-50,T(-.008),a+12,T(-.008),teal,2)
label(a-60,T(-.008)+8,'颈根',25,teal,True,'end')
label(R(.036),T(.003),'上颈',25,berry,True,'middle')
label(1155,983,'取样位置',25,muted,True)
label(1587,983,'Z',25,muted,True,'end')
label(1810,983,'前后深度',25,muted,True,'end')
label(2045,983,'左右宽度',25,muted,True,'end')
line(1152,1001,2050,1001)
for k,(name,zval,poly,col) in enumerate([
 ('上颈','0.950',topring,berry),('内接环',f'{Z0:.5f} – {Z1:.5f}',joinring,gold),('颈根','0.924',basering,teal)]):
 y=1058+k*86
 dot(1167,y-10,8,col)
 label(1190,y,name,28,col,True)
 label(1587,y,zval,26,ink,False,'end')
 for x,num in zip((1810,2045),np.ptp(poly,axis=0)):
    label(x,y,f'{num:.6f}',28,ink,True,'end')
 if k<2:line(1152,y+28,2050,y+28,soft)
label(68,1367,'接合线由 %s 段组成，实测为单一闭环。'%format(seam['points'],','),27,ink,True)
label(2093,1367,'上颈与颈根依旧可以拆分。此图只核验静态连接，转头时仍需重新检查。',25,muted,False,'end')
svg.append('</svg>')
(HERE/'sections.svg').write_text('\n'.join(svg)+'\n')
im.resize((W,H),Image.Resampling.LANCZOS).save(HERE/'sections.png')
