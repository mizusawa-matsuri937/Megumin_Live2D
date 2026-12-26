"""Draw only measured section lines and selected annotations. No render editing."""
from collections import defaultdict
from functools import lru_cache
from PIL import Image,ImageDraw,ImageFont
from fit import *

def curves(points,faces,axis,h):
    seg=plane(points.astype(float),faces,axis,h).reshape(-1,2,3)
    if axis==1:
        seg=seg[seg[:,:,2].min(1)<.101]
        for i in [0,1]:
            clip=seg[:,i,2]>.101
            a=seg[clip,i]; b=seg[clip,1-i]
            seg[clip,i]=b+(a-b)*((.101-b[:,2])/(a[:,2]-b[:,2]))[:,None]
    nodes,edge=np.unique(np.round(seg.reshape(-1,3),8),axis=0,return_inverse=True)
    conn=defaultdict(list)
    for i,j in edge.reshape(-1,2):
        if i==j: continue
        conn[i].append(j);conn[j].append(i)
    assert all(len(nb)<=2 for nb in conn.values())
    paths=[]
    while conn:
        i=next((v for v in conn if len(conn[v])==1), next(iter(conn)))
        ids=[i]
        while i in conn:
            j=conn[i].pop()
            conn[j].remove(i)
            if not conn[i]:del conn[i]
            if not conn[j]:del conn[j]
            i=j;ids.append(i)
        if ids[-1]!=ids[0]:
            assert axis==1 and nodes[ids[0],2]>=.10099 and nodes[ids[-1],2]>=.10099
        paths.append(nodes[ids][:,[0,3-axis]])
    return paths

s=2
paper='#f3f5f8'; ink='#193349';muted='#526a7f'; faint='#dce5eb';white='#ffffff'
teal='#08776f'; mint='#c4e6df';gold='#99672d';ochre='#f1e5d4';rose='#9a365c'
img=Image.new('RGB',(s*2560,s*1712),paper)
draw=ImageDraw.Draw(img)
@lru_cache(maxsize=None)
def font(size,mode='plain'):
    path={'bold':'STHeiti Medium.ttc','plain':'STHeiti Light.ttc','mono':'Menlo.ttc'}[mode]
    return ImageFont.truetype('/System/Library/Fonts/'+path,s*size,index=1 if mode!='mono' else 0)

def pt(p):return tuple(round(x*s) for x in p)
def line(*pts,color=faint,w=2):draw.line([pt(p) for p in pts],fill=color,width=w*s,joint='curve')
def dot(p,color,r=8):
    x,y=pt(p)
    draw.ellipse((x-s*r,y-s*r,x+s*r,y+s*r),fill=color,outline=white,width=s*2)
def label(x,y,value,size=32,color=ink,mode='plain',align='l'):
    draw.text(pt((x,y)),value,fill=color,font=font(size,mode),anchor=align+'m')
def box(x,y,x2,y2,color=white,r=28):
    draw.rounded_rectangle((*pt((x,y)),*pt((x2,y2))),fill=color,radius=r*s,outline=faint,width=2*s)
def dash(x1,x2,y,color=muted,w=2):
    for x in range(int(x1),int(x2),21):line((x,y),(min(x2,x+12),y),color=color,w=w)

def plot(origin,mult,axis,h,show_probe=False):
    def loc(x,y):return origin[0]+x*mult,origin[1]-y*mult
    for x,y,c,shade in [(X,f,gold,ochre),(V,F,teal,mint),(seat(V),F,rose,None)]:
        if shade is None and not show_probe:continue
        for curve in curves(x,y,axis,h):
            pts=[loc(u,v) for u,v in curve]
            if shade:
                draw.polygon([pt(p) for p in pts],fill=shade)
                line(*pts,w=4,color=c)
            else:
                start,end=sorted([np.argmin(curve[:,0]),np.argmax(curve[:,0])])
                line(*pts[start:end+1],w=4,color=c)
    return loc

a=json.loads((HERE/'support.json').read_text())
L=a['L'];R=a['R']
path=Path(sys.argv[1]) if len(sys.argv)>1 else ROOT/'work/support_K.npz'
assert hashlib.sha256(path.read_bytes()).hexdigest()==a['sha256']
X,f,i=boot(1);V,F=foot_surface(path,1)

label(80,57,'E01   /   MEGUMIN     ·     FOOT  STUDY',28,rose,'mono')
label(77,136,'双足接地与校靴空间',63,ink,'bold')
for x,head,v in [(1260,'足长  X  /  BU','%.6f'%L['stand']['length_x']),(1650,'足宽  Y  /  BU','%.6f'%L['stand']['width_y']),(2040,'平底头身比','%.4f'%L['flat_height_heads'])]:
    label(x,70,head,30,muted)
    label(x,135,v,49,ink,'mono')

box(72,220,1450,1400)
box(1478,220,2488,1400)
label(122,286,'左足纵剖面',39,ink,'bold')
label(1402,286,'Y = 0.06510    /    +X →',29,muted,'mono','r')
for x,c,title in [(130,gold,'A03 靴外壳'),(440,teal,'E01 平底'),(728,rose,'试摆足底'),(1012,ink,'估计骨点与支点投影')]:
    dot((x,348),c,10);label(x+21,348,title,28,muted)
side=plot((328,1248),8440,1,.06510,True)
line((197,1248),(1400,1248),color=ink,w=3)
dash(191,1396,side(0,.018)[1],teal)
label(186,1248,'0.000',25,ink,'mono','r')
label(186,side(0,.018)[1],'0.018',25,teal,'mono','r')
for x in [0,.02,.04,.06,.08,.10,.12]:
    u,v=side(x,0)
    line((u,v+1),(u,v+13),color=ink,w=3)
    label(u,v+42,'%.2f'%x,24,muted,'mono','m')
label(135,1354,'足跟和前掌同步接地。换成平地时整身下移 0.018 BU，骨长保持不变。',30,teal,'bold')
ankle=side(.0185,.054)
line(ankle,(800,592),(867,592),color=ink,w=2)
dot(ankle,ink,10);label(886,575,'踝轴候选',31,ink,'bold')
label(886,622,'X 0.0185   Z 0.0540',27,muted,'mono')
root=side(.074,.0252)
line(root,(1050,790),(1116,790),color=ink,w=2)
dot(root,ink,10);label(1138,789,'趾根候选',30,ink,'bold')
for name,title in [('heel','足跟'),('ball','前掌')]:
    p=L['stand']['supports'][name]['xyz']
    x,y=side(p[0],p[2]);dot((x,y),ink,10)
    line((x,y-10),(x,y-58),color=ink,w=2)
    label(x,y-86,title,26,ink,'bold','m')
label(1530,286,'左足横剖面',39,ink,'bold')
label(2442,286,'Z = 0.02400    /    +X →',29,muted,'mono','r')
horizontal=plot((1632,1025),6890,2,.024)
label(1531,365,'外侧  +Y',25,muted)
label(1531,770,'内侧',25,muted)
label(1540,823,'踝轴和趾根候选由新足形推定。左右距离均由三角面实测。',27,muted)
line((1530,864),(2438,864))
label(1531,919,'平底姿态  /  BU',28,muted,'bold')
label(2162,919,'左足',28,muted,'bold','r');label(2427,919,'右足',28,muted,'bold','r')
for k,(cap,fn) in enumerate([
        ('鞋头与趾尖的 X 极值差',lambda t:t['stand']['front_ray']['x_bounds_delta_BU']),
        ('趾尖向前射线余量',lambda t:t['stand']['front_ray']['forward_clearance_BU']),
        ('趾列至靴壳最短距离',lambda t:t['stand']['toe_to_boot']['distance_BU']),
        ('足弓下缘最低处 Z',lambda t:t['stand']['supports']['arch']['minz'])]):
    y=1000+78*k
    label(1531,y,cap,30,ink)
    for t,x in [(L,2162),(R,2427)]:label(x,y,'%.6f'%fn(t),30,teal if k==2 else ink,'mono','r')
line((1530,1291),(2438,1291))
label(1531,1344,'外壳包络包含鞋材和内衬空间。足弓采样 X 在 0.039 至 0.045。',26,muted)
box(72,1434,2488,1647,'#f7edf1')
label(122,1499,'鞋垫高差试摆',35,rose,'bold')
label(464,1500,'踝部前俯 6°，根节点上移 0.00285 BU，趾端回平。原足跟和前掌支点分别到 Z 0.02144、0.01596。',33,ink)
label(122,1584,'左右足均未与原靴外壳相交。原靴未分出鞋垫，试摆仅验证可用空间。鞋垫、袜厚与靴内层仍需另配。',32,muted)
img.resize((2560,1712),Image.Resampling.LANCZOS).save(HERE/'support.png')
