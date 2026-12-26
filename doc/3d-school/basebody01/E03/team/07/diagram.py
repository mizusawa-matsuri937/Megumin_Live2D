"""Make a measured chart, not a Blender appearance render.
Use the project's numerical Python with --data, then Pillow Python without arguments."""
from pathlib import Path
import sys, json
import numpy as np

here=Path(__file__).resolve().parent


def numeric():
    import test_spine as study
    from spine import weights
    z = np.linspace(.62,.92,301)
    w = weights(np.column_stack((z*0,z*0,z)))
    profiles={}
    for k in ('shirt_eval','shorts_eval'):
        mesh=study.load(k)
        v, f=mesh['v'],mesh['f']
        fixed=.033
        use=(v[f,0].min(1)<fixed)&(v[f,0].max(1)>=fixed)
        if k=='shirt_eval':
            use &= np.abs(v[f,1]).max(1)<.088
        ff=f[use]
        e=np.roll(ff,1,axis=1)
        sel=(v[ff,0]<fixed)!=(v[e,0]<fixed)
        i,j=ff[sel],e[sel]
        assert len(i)==2*len(ff)
        alpha=((fixed-v[i,0])/(v[j,0]-v[i,0]))[:,None]
        paths=[]
        for case in ('rest','sideL20'):
            pose=study.fk(study.TESTS[case])
            q=study.deform(v,study.w_for(v,'C'),pose,'C')[0]
            paths.append((q[i]+alpha*(q[j]-q[i]))[:,1:])
        profiles[k]=paths
    m,t,_,_=study.fk(study.TESTS['sideL20'])
    joints=np.einsum('ijk,ik->ij',m,study.axes)+t
    study.save('plot.json',dict(z=z,weights=w,profiles=profiles,anchors=joints[:4,1:],
        rest=study.axes[:4,1:]))


if '--data' in sys.argv:
    numeric()
    sys.exit()

from PIL import Image, ImageDraw, ImageFont
from xml.sax.saxutils import escape
from functools import lru_cache

W,H,K=1680,1080,2
bg='#f3f0eb'; ink='#28232c'; sub='#655e68'; accent='#982f46'; grid='#ded9d5'; paper='#fffefa'
teal='#17776d'; plum='#79547b'; muted='#b3abb0'; light='#e5f2ed'
image=Image.new('RGB',(W*K,H*K),bg)
draw=ImageDraw.Draw(image)
svg=['<svg xmlns="http://www.w3.org/2000/svg" width="1680" height="1080" viewBox="0 0 1680 1080"><rect width="1680" height="1080" fill="'+bg+'"/>']
@lru_cache(None)
def font(size,bold,latin):
    face='Avenir Next.ttc' if latin else 'Hiragino Sans GB.ttc'
    i=(0 if bold else 2) if latin else (2 if bold else 0)
    return ImageFont.truetype('/System/Library/Fonts/'+face,size*K,index=i)

def txt(x,y,s,size=23,color=ink,bold=False,align='l',latin=False):
    f=font(size,bold,latin)
    anchor={'l':'start','m':'middle','r':'end'}[align]
    face='Avenir Next, Helvetica, Arial, sans-serif' if latin else 'Hiragino Sans GB, PingFang SC, sans-serif'
    draw.text((x*K,y*K),s,anchor=align+'s',font=f,fill=color)
    svg.append(f'<text x="{x}" y="{y}" text-anchor="{anchor}" fill="{color}" font-size="{size}" font-weight="{600 if bold else 400}" font-family="{face}">{escape(s)}</text>')

def rect(x,y,w,h,r=15,c=paper):
    draw.rounded_rectangle((x*K,y*K,(x+w)*K,(y+h)*K),r*K,c)
    svg.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{c}"/>')

def dot(x,y,r,c):
    draw.ellipse(((x-r)*K,(y-r)*K,(x+r)*K,(y+r)*K),fill=c)
    svg.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{r}" fill="{c}"/>')

def lines(points,c=grid,width=1):
    draw.line([(round(x*K),round(y*K)) for x,y in points],fill=c,width=round(width*K),joint='curve')
    seq=' '.join(f'{x:.2f},{y:.2f}' for x,y in points)
    svg.append(f'<polyline points="{seq}" fill="none" stroke="{c}" stroke-width="{width}" stroke-linejoin="round" stroke-linecap="round"/>')

def line(x,y,xx,yy,c=grid,width=1):
    lines([(x,y),(xx,yy)],c,width)

d=json.loads((here/'plot.json').read_text())
study=json.loads((here/'metrics.json').read_text())
txt(62,55,'E03    /    07      ·      TORSO     /     N01',21,accent,True,latin=True)
txt(62,117,'躯干试弯与腰部形状保持',46,ink,True)
txt(1618,67,'躯干局部数值试验',22,accent,True,'r')
txt(1618,111,'11,486 点  ·  22,528 个三角面  ·  45 个独立姿态',22,sub,False,'r')
rect(52,154,918,476)
rect(988,154,640,476)
txt(82,207,'五段权重沿高度的变化',27,ink,True)
txt(932,205,'方案 C',21,teal,True,'r')
txt(82,244,'骨盆先稳定，两段腰椎与胸廓共同承担弯曲。每点权重之和为 1。',20,sub)
xx=lambda z:136+(z-.62)/.30*784
yy=lambda v:495-v*202
for v in np.arange(5)*.25:
    y=yy(v)
    txt(117,y+6,f'{v:.2f}',18,sub,False,'r',True)
    line(136,y,920,y)
for i in range(7):
    z=.62+.05*i
    x=xx(z)
    line(x,293,x,495,grid)
    txt(x,525,f'{z:.2f}',18,sub,False,'m',True)
txt(923,272,'Z  /  BU',16,sub,True,'r',True)
for j,(name,values) in enumerate(d['weights'].items()):
    c=[accent,'#c07d24',teal,plum,'#3572a9'][j]
    z=np.array(d['z'])
    ar=np.array(values)
    ix=ar>.00001
    lines(list(zip(xx(z[ix]), yy(ar[ix]))),c,4)
    x=[100,242,394,553,703][j]
    line(x,578,x+31,578,c,5)
    txt(x+43,585,name,20,ink,False,'l',True)
txt(1018,207,'向左侧弯 20°',27,ink,True)
txt(1018,244,'取运动衫和短裤的 X = 0.033 BU 材料截线。',20,sub)
def project(p):
    y,z = np.asarray(p).T
    return np.column_stack((1255+y*1360,542-(z-.626)*1360))
for i in (0,1):
    for key,c in [('shirt_eval',accent),('shorts_eval',plum)]:
        p=project(d['profiles'][key][i])
        for a,b in p.reshape(-1,2,2):
            lines([a,b],c if i else '#c8c1c5',2.8 if i else 1.65)
    pts=project(d['anchors' if i else 'rest'])
    lines(pts,teal if i else '#c8c1c5',3 if i else 2)
    for x,y in pts:
        dot(x,y,5.5,teal if i else muted)
for j,(c,t) in enumerate([(muted,'静止'),(teal,'骨链'),(accent,'上衣'),(plum,'短裤')]):
    y=302+j*50
    line(1464,y,1491,y,c,4)
    txt(1503,y+7,t,19,sub)
txt(1018,590,'同一批三角面上的材料点随骨链移动，坐标等比投影。',19,sub)
rect(52,649,1576,342)
txt(82,701,'权重范围和蒙皮方式如何影响形变',27,ink,True)
txt(1597,700,'15 组测试取极值，越接近静止值越好',20,sub,False,'r')
txt(84,752,'候选',20,sub)
txt(725,752,'主伸长比范围  ·  静止值 1',20,sub,False,'m')
txt(1220,752,'最大体积变化',20,sub,False,'r')
txt(1576,752,'最大相邻面夹角变化',20,sub,False,'r')
line(82,769,1596,769)
for j,(k,m) in enumerate(study['cases'].items()):
    y=807+j*67
    clr=[accent,plum,teal][j]
    if j==2:
        rect(70,y-30,1530,59,8,light)
    txt(89,y+8,k,25,clr,True,'l',True)
    title=['窄过渡，双四元数','宽过渡，线性混合','宽过渡，双四元数'][j]
    txt(143,y+7,title,23,ink,True if j==2 else False)
    entries=[m for seq in m['runs'].values() for m in seq]
    lo=min(s['min_stretch'] for s in entries)
    hi=max(s['max_stretch'] for s in entries)
    dv=max(abs(s['slab_volume_ratio']-1)*100 for s in entries)
    ang=max(s['dihedral_change_max_deg'] for s in entries)
    line(555,y,895,y,'#e6dedb',5)
    line(725,y-16,725,y+16,muted,2)
    l=725+500*(lo-1)
    r=725+500*(hi-1)
    line(l,y,r,y,clr,6)
    dot(l,y,6,clr)
    dot(r,y,6,clr)
    txt(525,y+8,f'{lo:.3f}',22,clr,True,'r',True)
    txt(925,y+8,f'{hi:.3f}',22,clr,True,'l',True)
    txt(1219,y+8,f'{dv:.3f}%',24,clr,True,'r',True)
    txt(1575,y+8,f'{ang:.2f}°',24,clr,True,'r',True)
txt(66,1039,'体积测量取原始 Z 位于 0.625 至 0.815 BU 的完整面，并临时封闭两端。图中只计算躯干骨链，整身联动另验。',20,sub)
txt(1618,1039,'E03   /   07',18,accent,True,'r',True)
svg.append('</svg>')
(here/'torso.svg').write_text('\n'.join(svg)+'\n')
image.resize((W,H),Image.Resampling.LANCZOS).save(here/'torso.png')
