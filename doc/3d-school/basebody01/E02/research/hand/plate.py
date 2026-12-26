"""A measured UV-geometry chart. No image inputs."""
from strain import *
from PIL import Image,ImageDraw,ImageFont
from functools import lru_cache
v,t,c,e,a,b,x,y=load()
S=2
W,H=2880,2048
dark='#182e44';muted='#4b6176';bg='#f5f7f9';accent='#376a70';red='#b0334a'
palette=['#ffffff','#b3e1d8','#6cbaae','#397f87','#df9748','#ad2f45']
im=Image.new('RGB',(W*S,H*S),bg);draw=ImageDraw.Draw(im)
@lru_cache(None)
def face(size,bold,latin):
    name='Avenir Next.ttc' if latin else 'Hiragino Sans GB.ttc'
    idx=(0 if bold else 2)if latin else(2 if bold else 0)
    return ImageFont.truetype('/System/Library/Fonts/'+name,S*size,index=idx)
def label(x,y,text,size=32,bold=False,color=dark,anchor='lm',latin=False):
    draw.text((x*S,y*S),text,font=face(size,bold,latin),fill=color,anchor=anchor)
def line(x,y,r,z,color='#cedbe1',w=1):
    draw.line([x*S,y*S,r*S,z*S],color,int(w*S))
def box(x,y,w,h,color):
    draw.rectangle([x*S,y*S,(x+w)*S,(y+h)*S],color)
X,Y,N=107,214,1700
label(82,72,'E02    /    HAND UV',27,True,accent,latin=True)
label(80,139,'手部 · 独立 UV 展开',59,True)
label(X+N,143,'右手局部坐标   /   v2 方向伸缩比',30,False,muted,'rm')
M=N*S
canvas=np.zeros((M,M),'u1')
lib=cc('paint.cpp');lib.paint.argtypes=[i,i,p,p,p,p]
pts=np.ascontiguousarray(b*(M/4096.))
lib.paint(len(t),M,*map(pointer,[t,pts,y,canvas]))
lut=np.array([[int(z[j:j+2],16)for j in [1,3,5]]for z in palette],'u1')
im.paste(Image.fromarray(lut[canvas]),(X*S,Y*S))
label(628,344,'在三维表面取一个小圆，展开后会变成椭圆。',30,False,muted)
label(628,405,'长短轴之比越接近 1，局部角度保留得越好。',30,False,muted)
for j in range(5):
    frac=j/4
    label(X+N*frac,Y+N+36,f'{frac:.2f}',22,False,muted,'mm',True)
    label(X-16,Y+N*(1-frac),f'{frac:.2f}',22,False,muted,'rm',True)
line(1860,74,1860,1990,w=2)
label(108,2002,'+U  →      +V  ↑',25,False,muted)
label(X+N,2002,'颜色按三角面统计。微小面以所在像素的最大伸缩比着色。',25,False,muted,'rm')
U=1910
label(U,75,'01   /   保留范围',29,True,accent)
label(U,147,'每手 62 岛，保留原缝',43,True)
label(U,221,'左手按原始面序反绕并沿 U 镜像。',32,False,muted)
label(U,303,'方向伸缩比',28,True,muted)
label(2780,303,'右手面数',28,True,muted,'rm')
for j,(group,n) in enumerate(zip(['1.00 至 1.25','1.25 至 1.60','1.60 至 2.00','2.00 至 4.00','4.00 及以上'],np.histogram(y,[1,1.25,1.6,2,4,np.inf])[0])):
    sy=369+j*62
    box(U,sy-15,35,30,palette[j+1]);label(U+62,sy,group,32);label(2780,sy,f'{n:,}',34,True,dark,'rm',True)
line(U,679,2780,679,w=2)
label(U,731,'02   /   同一个面，优化前后',29,True,accent)
highlight=1701061
center=(a[t[highlight]].mean(0)+b[t[highlight]].mean(0))/2
def crop(q,ratio,xoff,title):
    z=390;mx=S*z;span=5.9
    tile=Image.new('RGB',(mx,mx),'white');p=ImageDraw.Draw(tile)
    near=np.abs(q-center).max(1)<span*1.5
    subset=np.flatnonzero(near[t].any(1))
    sample=lambda tri:(q[tri]-center)*[mx/span,-mx/span]+mx/2
    for j in [*subset,highlight]:
        xy=list(map(tuple,sample(t[j])))
        p.polygon(xy,fill='#e5f3f0'if j!=highlight else '#f4b9ae',outline='#789f9d'if j!=highlight else red,width=S*(1 if j!=highlight else 4))
    im.paste(tile,(xoff*S,810*S))
    label(xoff+z/2,1254,title+'   '+f'{ratio[highlight]:.3f}',34,True,dark,'mm')
crop(a,x,U,'初版')
crop(b,y,U+475,'v2')
label(U,1330,'右手面 1,701,061（从 0 起），同尺度。',30,False,muted)
label(U,1395,'全手第 99.9 百分位从 8.691 降至 2.861。',30,False,muted)
line(U,1460,2780,1460,w=2)
label(U,1515,'03   /   单精度打包复查',29,True,accent)
for j,(k,r) in enumerate([('单手实测三角面','3,750,643'),('反向面和零面积面','0'),('异常接触与重叠','0'),('手内最窄岛间距，按 4K 折算','2.282 px')]):
    sy=1600+77*j
    label(U,sy,k,31);label(2780,sy,r,34,True,dark,'rm',True)
label(U,1937,'右手 v2 的伸缩比峰值仍有 14.540。',29,False,muted)
label(U,1994,'后续烘焙时需复核边界留白和缩图采样。',29,False,muted)
im.resize((W,H),Image.Resampling.LANCZOS).save(here/'overview.png')
memory()
