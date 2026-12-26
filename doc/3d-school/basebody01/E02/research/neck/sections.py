"""Render a technical plot from real 3D sections and UVs, never from a character image."""
import sys
sys.dont_write_bytecode=True
from functools import lru_cache
from PIL import Image,ImageDraw,ImageFont
from profile import data,slice_points,N,HERE,np,json

v,f,u,t,p,body,upper,bridge,uv,cap=data()
stats=json.loads((HERE/'profile.json').read_text())
report=json.loads((HERE/'checks.json').read_text())
assert N.sha(HERE/'join.npz')==report['sha256']==stats['join_sha256']
W,H,S=2360,1520,2
paper='#F6F7FA';white='#FFFFFF';ink='#252737';muted='#616676';rule='#DBDFE7';grid='#E9ECF1'
berry='#96304A';teal='#126660';gold='#AA6815';light='#D59B4F'
im=Image.new('RGB',(W*S,H*S),paper)
draw=ImageDraw.Draw(im)
def px(x):return round(float(x)*S)
def box(x,y,w,h,col):
    draw.rectangle([px(x),px(y),px(x+w),px(y+h)],fill=col)
def path(xy,col,w=2):
    draw.line([(px(x),px(y)) for x,y in xy],fill=col,width=px(w),joint='curve')
def line(x,y,r,s,col=rule,w=2):
    path(((x,y),(r,s)),col,w)
def dot(x,y,r,col):
    draw.ellipse([px(x-r),px(y-r),px(x+r),px(y+r)],fill=col)
@lru_cache(None)
def font(n,b):
    return ImageFont.truetype('/System/Library/Fonts/STHeiti '+('Medium' if b else 'Light')+'.ttc',n*S)
def txt(x,y,text,n=26,col=ink,b=False,a='l'):
    ff=font(n,b)
    draw.text((px(x),px(y)),text,font=ff,fill=col,anchor=a+'s')
def clip(A,B,limits):
    # Liang–Barsky segment clip in world coordinates.
    d=B-A;a,b=0.,1.
    for j,(lo,hi) in enumerate(limits):
        if abs(d[j])<1.e-12:
            if A[j]<lo or A[j]>hi:return None
        else:
            s,t=(lo-A[j])/d[j],(hi-A[j])/d[j]
            a=max(a,min(s,t));b=min(b,max(s,t))
            if a>b:return None
    return A+a*d,A+b*d
def key(x,y,color,text):
    line(x,y-8,x+31,y-8,color,5)
    txt(x+42,y,text,24,color,True)
def edge_pair(xy,col,w=2):
    path(xy,col,w)
    for x,y in xy:dot(x,y,w*.5,col)
box(68,56,9,110,berry)
txt(106,86,'惠惠    /    标准身体     E02     ·     静态接续',30,berry,True)
txt(103,160,'上颈与颈根共用同一层表面',53,ink,True)
txt(2293,86,'K     /     静止 A-Pose     /     三维剖面',28,muted,True,'r')
txt(2293,155,'+X 朝前      +Y 朝角色左侧      +Z 向上      ·      单位 BU',27,muted,False,'r')
box(65,214,1194,782,white)
box(1280,214,1015,782,white)
box(65,1018,1194,414,white)
box(1280,1018,1015,414,white)
txt(108,277,'后颈纵向剖面',35,ink,True)
key(730,275,berry,'上颈');key(883,275,gold,'过渡带');key(1032,275,teal,'颈根')
txt(108,328,'取近正中的 Y=0.000004 平面。轮廓内侧向右，两个视图共用比例尺。',25,muted)
def plot(x0,label0,series):
    xmin,xmax,zmin,zmax=.013,.025,.930,.942
    k=38000
    X=lambda x:x0+(x-xmin)*k
    Z=lambda z:416+(zmax-z)*k
    txt(X(.019),389,label0,30,ink,True,'m')
    for z in [.930,.932,.934,.936,.938,.940,.942]:
        line(X(xmin),Z(z),X(xmax),Z(z),grid,2)
        txt(X(xmin)-15,Z(z)+7,f'{z:.3f}',21,muted,False,'r')
    for x in [.013,.016,.019,.022,.025]:
        line(X(x),Z(zmin),X(x),Z(zmax),grid,2)
        txt(X(x),Z(zmin)+34,f'{x:.3f}',21,muted,False,'m')
    for vv,ff,col in series:
        mask=(vv[ff,2].min(1)<=zmax)&(vv[ff,2].max(1)>=zmin)
        seg=slice_points(vv,ff[mask],1,.000004)
        for s in seg:
            b=clip(s[0,[0,2]],s[1,[0,2]],[(xmin,xmax),(zmin,zmax)])
            if b is not None:
                edge_pair([(X(q[0]),Z(q[1])) for q in b],col,5)
    txt(X(xmin),957,'后方',22,muted)
    txt(X(xmax),957,'向前  →',22,muted,False,'r')
    return X,Z
x,z=plot(177,'E01   两层搭接',[(v,f,teal),(u,t,berry)])
x2,z2=plot(755,'E02   单层接续',[(p,body,teal),(p,upper,berry),(p,bridge,gold)])
line(x(.0184),z(.9362),x(.0201),z(.9362),muted,1.5)
txt(x(.02035),z(.9362)+8,'相交',22,muted)
line(x2(.0184),z2(.9362),x2(.0201),z2(.9362),gold,1.5)
txt(x2(.02035),z2(.9362)+8,'连续',22,gold,True)
txt(1323,277,'过渡带正面布线',35,ink,True)
txt(1323,328,'取颈前中央局部。上下两端直接复用原有顶点，过渡带由下向上加密。',24,muted)
Y=lambda y:1788+73000*y
Z=lambda z:377+73000*(.9396-z)
bounds=[(-.0063,.0063),(.93355,.9396)]
for ff,col in ((upper,berry),(body,teal),(bridge,gold)):
    # Orthographic +X camera, +Y to the right. Show the anterior cross-section only.
    q=p[ff]
    m=(q[:,:,0].min(1)>.049)&(q[:,:,1].min(1)<.0063)&(q[:,:,1].max(1)>-.0063)&(q[:,:,2].max(1)>.93355)&(q[:,:,2].min(1)<.9396)
    e=np.unique(np.sort(N.collect(ff[m]),1),axis=0)
    for a,b in p[e][:,:,[1,2]]:
        edge=clip(a,b,bounds)
        if edge is not None:path([(Y(x),Z(z)) for x,z in edge],col,1.5)
for name,colour in (('upper_ring',berry),('lower_ring',teal)):
    pts=p[np.load(HERE/'join.npz')[name]]
    for x,y,z in pts:
        if x>.049 and abs(y)<.0063:dot(Y(y),Z(z),4.2,colour)
for i,(color,header,detail) in enumerate([(berry,'344 点','上颈边界'),(gold,'8 圈','新增 1,912 点'),(teal,'128 点','颈根边界')]):
    X=1470+317*i
    if i:line(X-159,866,X-159,952,rule)
    txt(X,898,header,34,color,True,'m')
    txt(X,945,detail,25,muted,False,'m')
txt(108,1080,'外轮廓偏差',35,ink,True)
key(844,1077,berry,'最大值');key(1050,1077,teal,'P95')
txt(108,1128,'与 E01 在相同高度和方向的最外层比较。共 77 层，每层 1,440 条射线。',24,muted)
X=lambda z:256+(z-.934501)/(.939044-.934501)*906
D=lambda d:1340-d*1.95e6
for j in range(5):
    d=.00002*j
    line(X(.934501),D(d),X(.939044),D(d),grid,2)
    txt(230,D(d)+7,'0' if not j else f'{d:.5f}',21,muted,False,'r')
for z in np.arange(.935,.9392,.001):
    line(X(z),1184,X(z),1340,grid,1)
    txt(X(z),1379,f'{z:.3f}',22,muted,False,'m')
txt(1204,1379,'Z',23,muted,True,'r')
for color,j in [(berry,2),(teal,1)]:
    curve=[(X(d['z_BU']),D(d['abs_BU_median_p95_max'][j])) for d in stats['sample_table']]
    path(curve,color,4)
txt(1323,1080,'独立 UV 草案',35,ink,True)
txt(1323,1128,'颈后开缝，顶盖单独展开。两片按相同面积比例排布。',24,muted)
for k,col,fill in [(~cap,teal,'#DDEFEA'),(cap,berry,'#F4DEE6')]:
    xy,j=np.unique(uv[k].reshape(-1,2),axis=0,return_inverse=True)
    edges=N.boundaries(j.reshape(-1,3))
    nxt=dict(edges.tolist());seq=[edges[0,0]]
    while nxt[seq[-1]]!=seq[0]:seq.append(nxt[seq[-1]])
    P=[(1345+327*x,1400-327*y) for x,y in xy[seq]]
    draw.polygon([(px(x),px(y)) for x,y in P],fill=fill)
    path(P+[P[0]],col,2.5)
txt(1548,1250,'顶盖',23,berry,True)
txt(1507,1370,'颈部与过渡带',22,teal,True,'m')
line(1710,1177,1710,1385,rule)
for i,(text,val) in enumerate([('上颈保留点','21,040'),('过渡带三角面','4,296'),('UV 三角面','46,030'),('重叠 / 翻面','0 / 0')]):
    y=1204+i*59
    txt(1760,y,text,26,muted)
    txt(2231,y,val,29,ink,True,'r')
txt(66,1485,'最大径向偏差 0.00007185 BU，按 A03 全身正交比例折合约 0.15 像素。',25,ink,True)
txt(2294,1485,'上颈中线前倾 7.83°。头与身体仍能独立拆装。',25,muted,False,'r')
im.resize((W,H),Image.Resampling.LANCZOS).save(HERE/'sections.png')
