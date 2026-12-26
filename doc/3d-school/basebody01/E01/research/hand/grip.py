"""Cross sections perpendicular to the actual grip axis at two nearest witnesses."""
import sys, json
from pathlib import Path
from PIL import Image, ImageDraw, ImageChops
import numpy as np
HERE=Path(__file__).resolve().parent
E=HERE.parents[1]
sys.path[:0]=[str(E/'src'),str(HERE.parent/'wrist')]
import hand as pose
import chart
from cuff import slice_segments,contours
chart.OUT=HERE
R=json.loads((HERE/'final_rod.json').read_text())['cylinder']
c=np.array(R['center_BU']);axis=np.array(R['axis']);r=R['radius_BU']
data=np.load(E/'work/hand.npz')
N=data['L'][:3,:3].astype(float)
back=N[:,0]-axis*np.dot(N[:,0],axis)
back/=np.linalg.norm(back)
up=np.cross(back,axis)
if up@N[:,2]<0:up=-up
B=np.stack([back,up,axis]).T
H,G,meta=pose.deform(data['H'],data['G'],'rod')
def local(v,m):
    m=m.astype(float)
    world=(v.astype(float)@m[:3,:3].T+m[:3,3]).astype('f')
    return (world-c)@B
pieces={'H02-S':(local(H,data['L']),data['HF'][:,::-1]),
        'G02':(local(G,data['LG']),data['GF'][:,::-1])}
def nearest(seg):
    a=seg[:,0];d=seg[:,1]-a
    t=np.clip(-(a[:,:2]*d[:,:2]).sum(1)/np.maximum(1.e-30,(d[:,:2]**2).sum(1)),0.,1.)
    points=a+d*t[:,None]
    j=np.argmin(np.linalg.norm(points[:,:2],axis=1))
    return points[j],float(np.linalg.norm(points[j,:2])-r)

def station(name,region):
    face=R['tests'][name]['by_region'][region]
    v,f=pieces[name]
    p=v[f[face['face']]]
    q,g=nearest(np.stack([p,np.roll(p,-1,axis=0)],axis=1))
    assert abs(g-face['gap_BU'])<1.e-9
    return q[2]

def cut(z):
    result={}
    for name,(v,f) in pieces.items():
        segments,_=slice_segments(v,f,z)
        lines=contours(segments,tol=1.e-9)
        node,gap=nearest(segments)
        result[name]=dict(contours=lines,nearest=node,gap=gap)
    return result

def panel(p,j,title,offset):
    x=100+1360*j
    d=cut(offset)
    W,H,S=1252,865,chart.SS
    scale=16600
    origin=np.array([570,442])
    pixel=lambda xy:np.rint((origin+xy*np.array([scale,-scale]))*S).astype(int)
    im=Image.new('RGB',(W*S,H*S),chart.PAPER)
    draw=ImageDraw.Draw(im)
    for n in range(-7,8):
        q=pixel(np.array([.010*n,.010*n]))
        draw.line([(q[0],0),(q[0],H*S)],fill=chart.GRID,width=S*2)
        draw.line([(0,q[1]),(W*S,q[1])],fill=chart.GRID,width=S*2)
    for name,fill,stroke,lw in [('H02-S',chart.MINT,chart.PINE,3),('G02','#d3dbee',chart.NAVY,2)]:
        mask=Image.new('1',im.size,0)
        for line in d[name]['contours']:
            ring=Image.new('1',im.size,0)
            a=list(map(tuple,pixel(line)))
            ImageDraw.Draw(ring).polygon(a,fill=1)
            mask=ImageChops.logical_xor(ring,mask)
        im.paste(fill,mask=mask)
        for line in d[name]['contours']:
            pts=list(map(tuple,pixel(line)))
            draw.line(pts+[pts[0]],fill=stroke,width=lw*S,joint='curve')
    center=origin*S
    radius=r*scale*S
    draw.ellipse([tuple(center-radius),tuple(center+radius)],fill='#f7deb2',outline='#9e5d16',width=3*S)
    draw.line([tuple(center-[17*S,0]),tuple(center+[17*S,0])],fill='#9e5d16',width=3*S)
    draw.line([tuple(center-[0,17*S]),tuple(center+[0,17*S])],fill='#9e5d16',width=3*S)
    # Position markers identify the two measured minima. Dot size has no metrical meaning.
    for name,col,sz in [('H02-S',chart.PINE,9),('G02',chart.NAVY,7)]:
        xy=pixel(d[name]['nearest'])
        draw.ellipse([tuple(xy-sz*S),tuple(xy+sz*S)],fill=col,outline=chart.PAPER,width=2*S)
    p.im.paste(im,(x*S,395*S))
    p.marker(x,326,'AB'[j],title,f'杆轴坐标   s = {offset:+.6f}')
    p.scale(x+1030,1215,scale*.005,'0.005')
    p.metric(x,1338,'手指至杆面',d['H02-S']['gap'],chart.PINE)
    p.metric(x+468,1338,'手套至杆面',d['G02']['gap'],chart.NAVY)
    p.metric(x+914,1338,'杆半径',r,'#9e5d16')
    return dict(s_BU=float(offset),center_BU=(c+offset*axis).tolist(),**{k:dict(gap_BU=v['gap'],contact_section_xy=v['nearest'].tolist(),loops=len(v['contours'])) for k,v in d.items()})

if __name__=='__main__':
    p=chart.Paper('04','握杆时的指腹与手套净距','左手 · 垂直于握杆轴的两个截面　｜　沿杆轴由小指侧向拇指侧为正，圆杆中点为零')
    tests=[panel(p,0,'无名指侧',station('H02-S','ring')),panel(p,1,'拇指与食指侧',station('G02','thumb'))]
    p.legend(100,'H02-S 皮肤',chart.PINE)
    p.legend(610,'G02 手套',chart.NAVY)
    p.legend(1060,'圆杆', '#9e5d16')
    p.label((2788,1568),'水平向右近手背，竖直向上近腕口',32,chart.MUTED,anchor='rm')
    p.label((100,1667),'圆点标出各截面距杆面最近处。线宽大于局部净距，间隙以三角面测量为准。此处检验静态避让，未施加握力或摩擦。',33,chart.INK)
    p.finish('grip.png')
    (HERE/'grip.json').write_text(json.dumps(dict(axes_columns=B.tolist(),cuts=tests),indent=2)+'\n')
    print(tests)
