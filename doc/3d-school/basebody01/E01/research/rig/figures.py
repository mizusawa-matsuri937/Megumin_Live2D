"""Project measured 3D vectors and proxy geometry onto diagnostic charts.
No source render or image is loaded. SVG and PNG share drawing coordinates.
"""
from pathlib import Path
import json,sys,html,math,functools
import numpy as np
from PIL import Image,ImageDraw,ImageFont
here=Path(__file__).resolve().parent
E=here.parents[1]
sys.path.insert(0,str(E/'src'))
import joints
from balance import hull
d=json.loads((E/'records/joints.json').read_text())
P={k:np.array(v['xyz']) for k,v in d['joints'].items()}
balance=json.loads((here/'balance.json').read_text())
INK='#192e44'; BLUE='#325572'; SOFT='#577087'; PAPER='#fbfcfd'; RULE='#d6dfe6'
RUBY='#9e3757'; WASH='#f7eaf0'; SEA='#14716c'; MINT='#dcefed'; LIGHT='#edf4f7'
GOLD='#aa601f'; OCHRE='#ffefd7'; WHITE='#ffffff'
@functools.lru_cache(None)
def font(size,bold):
    return ImageFont.truetype('/System/Library/Fonts/Hiragino Sans GB.ttc',size,index=2 if bold else 0)
def xy(p): return f'{p[0]:.2f},{p[1]:.2f}'
class Diagram:
    def __init__(self,w,h,name,title,desc):
        self.name=name
        self.w=w; self.h=h; self.s=2
        self.i=Image.new('RGB',(w*self.s,h*self.s),PAPER)
        self.d=ImageDraw.Draw(self.i)
        self.svg=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{w*2}" height="{h*2}" viewBox="0 0 {w} {h}"><title>{title}</title><desc>{desc}</desc>'
          '<g font-family="Hiragino Sans GB,PingFang SC,Microsoft YaHei,sans-serif" stroke-linecap="round" stroke-linejoin="round">']
        self.box(0,0,w,h,PAPER)
        self.box(0,0,w,9,RUBY)
        self.txt(56,68,title,45,INK,True)
        self.txt(57,123,desc,24,SOFT)
        self.txt(w-55,62,'MEGUMIN    /    E01',23,RUBY,True,'end')
        self.txt(w-55,111,'三维数据投影    ·    单位 BU',21,SOFT,False,'end')
        self.line([(56,157),(w-56,157)],RULE,2)
    def box(self,x,y,w,h,color,r=0):
        self.svg.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{color}"/>')
        self.d.rounded_rectangle([x*self.s,y*self.s,(x+w)*self.s,(y+h)*self.s],r*self.s,fill=color)
    def txt(self,x,y,t,size=22,color=INK,b=False,align='start'):
        family='600' if b else '400'
        self.svg.append(f'<text x="{x:.2f}" y="{y:.2f}" fill="{color}" font-size="{size}" font-weight="{family}" text-anchor="{align}" dominant-baseline="central">{html.escape(str(t))}</text>')
        pos={'start':'lm','middle':'mm','end':'rm'}[align]
        self.d.text((x*self.s,y*self.s),str(t),font=font(size*self.s,b),anchor=pos,fill=color)
    def line(self,pts,col=INK,width=2,dash=False):
        pts=np.asarray(pts)
        if dash:
            for a,b in zip(pts,pts[1:]):
                length=np.linalg.norm(a-b)
                if length<.001:continue
                for x in np.arange(0,length,14.):
                    self.line([a+(b-a)*(x/length),a+(b-a)*(min(length,x+7.)/length)],col,width)
            return
        self.svg.append(f'<polyline points="{" ".join(map(xy,pts))}" stroke="{col}" stroke-width="{width}" fill="none"/>')
        self.d.line([tuple(p*self.s) for p in pts],fill=col,width=max(1,round(width*self.s)),joint='curve')
    def polygon(self,poly,fill):
        self.svg.append(f'<polygon points="{" ".join(map(xy,poly))}" fill="{fill}"/>')
        self.d.polygon([tuple(p*self.s) for p in np.asarray(poly)],fill=fill)
    def circle(self,p,r,fill=WHITE,col=RUBY,lw=2):
        self.svg.append(f'<circle cx="{p[0]:.2f}" cy="{p[1]:.2f}" r="{r}" fill="{fill}" stroke="{col}" stroke-width="{lw}"/>')
        x,y=p
        self.d.ellipse([(x-r)*self.s,(y-r)*self.s,(x+r)*self.s,(y+r)*self.s],fill=fill,outline=col,width=round(self.s*lw))
    def finish(self):
        self.svg.append('</g></svg>')
        (here/(self.name+'.svg')).write_text('\n'.join(self.svg)+'\n')
        self.i.save(here/(self.name+'.png'),compress_level=6)
def landmarks(mode='K'):
    c=Diagram(1900,1670,'landmarks','关节定位与碰撞代理',
               '同尺度投影    /    静止 A-Pose    /    身体 '+mode+'    /    旋转中心候选，尚未做全身试弯')
    scale=1100; baseline=1506
    def z0(z):return baseline-z*scale
    def project(v,side=False):
        v=np.asarray(v)
        x=1040-(v[...,0]-.033)*scale if side else 450+v[...,1]*scale
        return np.stack((x,z0(v[...,2])),axis=-1)
    def p(k,side=False):return project(P[k],side)
    c.box(1290,189,552,1340,LIGHT,21)
    c.txt(450,199,'正面    /    左右按角色自身',25,BLUE,True,'middle')
    c.txt(1038,199,'左侧    /    朝前 ←',25,BLUE,True,'middle')
    for x in (450,1040):
        c.line([(x,233),(x,1504)],RULE,1,True)
    for n in range(6):
        z=1.1555-.205*n
        y=z0(z)
        c.line([(68,y),(1258,y)],RULE,1.6,n>1)
        c.txt(67,y-17,[f'发顶   {z:.4f}',f'下颏   {z:.4f}'][n] if n<2 else f'{n} H',18,SOFT)
    c.line([(68,baseline),(1258,baseline)],BLUE,2)
    c.line([(68,z0(.018)),(1258,z0(.018))],SEA,2)
    c.txt(70,baseline+21,'原靴 0.0000',18,BLUE)
    c.txt(70,z0(.018)-20,'足底 0.0180',18,SEA)
    label_pts={}
    for side in [False,True]:
        for ob in d['proxies']:
            if side and ob['key'].endswith('.R'): continue
            vv,ff=joints.proxy_mesh(ob)
            q=project(vv,side)
            key=ob['key'].split('.')[0]
            arm=key in ('palm','upper_arm','forearm','shoulder')
            color='#d5e2ee' if arm else '#d6eeeb'
            edge='#83a7c4' if arm else '#7db7b1'
            tri=q[ff]
            ab=tri[:,1]-tri[:,0];ac=tri[:,2]-tri[:,0]
            front=ff[ab[:,0]*ac[:,1]>ab[:,1]*ac[:,0]]
            rem=set()
            for f in front:
                c.polygon(q[f],color)
                for u,v in zip(f,np.roll(f,-1)):
                    if (v,u) in rem: rem.remove((v,u))
                    else: rem.add((u,v))
            for u,v in rem:c.line([q[u],q[v]],edge,1.8)
            for ring in q[1:-1].reshape(-1,ob['segments'],2):
                c.line(np.vstack([ring,ring[0]]),edge,1)
        ctr=np.asarray(balance[mode]['centroid_BU'])
        o=project(ctr,side)
        c.line([o,[o[0],z0(.018)]],GOLD,1.9,True)
        for key,dat in d['joints'].items():
            if side and key.endswith('.R'):continue
            if dat['kind'] in ('socket','root') or key=='pelvis':continue
            start=p(dat['parent'],side); end=p(key,side)
            small=dat['kind'] in ('digit','tip','toe')
            c.line([start,end],BLUE if small else INK,1.8 if small else 3.5)
        for key,dat in d['joints'].items():
            if side and key.endswith('.R'):continue
            if dat['kind'] in ('socket','root'):continue
            small=dat['kind'] in ('digit','tip','toe')
            col=SOFT if small else SEA if dat['kind']=='guide' else RUBY
            c.circle(p(key,side),2.1 if small else 6.5,WHITE,col,1.3 if small else 3.2)
        for k in ('chin','crown'):
            c.circle(p(k,side),5,WHITE,SEA,3)
        c.circle(o,7,OCHRE,GOLD,3)
        c.circle(o,2.2,GOLD,GOLD,1)
        for side_code in ['L','R']:
            if side and side_code=='R':continue
            for t in ('heel','ball'):
                pos=p(t+'.'+side_code,side)
                c.circle(pos,5,SEA,SEA,1)
    def call(key,x,y,label,side=False,align='start',col=BLUE):
        a=p(key,side)
        off=12 if align=='end' else -12
        if not side: c.line([a,[a[0]+(x-a[0])*.53,a[1]],[x+off,y]],SOFT,1.6)
        else:c.line([a,[a[0]+(x-a[0])*.33,y],[x+off,y]],SOFT,1.6)
        c.txt(x,y,label,21,col,True,align)
    for args in [('shoulder.R',191,538,'肩'),('elbow.R',185,682,'肘'),('wrist.R',151,833,'腕'),
                 ('knee.R',201,1099,'膝'),('ankle.R',203,1439,'踝')]:
        call(*args,align='end')
    for args in [('clavicle.L',654,491,'锁骨'),('twist_1.L',769,724,'旋转近端'),
                 ('twist_2.L',769,785,'旋转远端'),('seam.L',769,835,'腕接环'),
                 ('hip.L',603,949,'髋')]:
        call(*args)
    for args in [('head',1137,403,'颅底'),('upper_neck',1137,458,'上颈'),('neck',1137,511,'颈根'),
                 ('chest',1137,601,'胸廓'),('waist',1137,695,'腰椎'),('pelvis',1137,805,'骨盆'),
                 ('toe.L',1142,1453,'趾根')]:
        call(*args,side=True)
    c.txt(450,329,'1 H   /   0.2050',22,SOFT,True,'middle')
    c.txt(1040,323,'头部仅标发顶与下颏',18,SOFT,False,'middle')
    c.txt(450,1528,'角色右    ·    角色左',18,BLUE,False,'middle')
    c.txt(1040,1530,'足跟和前掌同时着地',18,SEA,False,'middle')
    x=1325
    c.txt(x,240,'左侧关节位置',28,INK,True)
    headers=[('部位',x),('X',1515),('Y',1652),('Z',1793)]
    for label,u in headers:
        c.txt(u,296,label,22,SOFT,True,'start' if u==x else 'end')
    for j,(k,label) in enumerate([('shoulder','肩'),('elbow','肘'),('wrist','腕'),('hip','髋'),('knee','膝'),('ankle','踝'),('toe','趾根')]):
        y=350+j*50
        c.line([(x,y-26),(1800,y-26)],RULE,1.5)
        c.txt(x,y,label,23,INK,True)
        for (_,u),n in zip(headers[1:],P[k+'.L']):c.txt(u,y,f'{n:.5f}',21,INK,False,'end')
    c.txt(x,730,'静止中心距',27,INK,True)
    specs=[('两肩',d['centers_BU']['shoulder']),('两髋',d['centers_BU']['hip']),
           ('两膝',d['centers_BU']['knee']),('两踝',d['centers_BU']['ankle'])]
    specs+=[(label,d['distances_BU']['L'][key]) for key,label in
            [('upper_arm','左上臂'),('forearm','左前臂'),('thigh','左大腿'),('shin','左小腿')]]
    for j,(label,len0) in enumerate(specs):
        y=788+j*46
        c.txt(x,y,label,22,BLUE)
        c.box(1440,y-5,235,10,'#dbe5ec',5)
        c.box(1440,y-5,235*len0/.325,10,SEA if j<4 else BLUE,5)
        c.txt(1800,y,f'{len0:.5f}',22,INK,False,'end')
    c.txt(x,1180,'身体层形心投影',27,INK,True)
    B=balance[mode]; uv=np.array(B['contact_hull_BU'])
    def top(v):return np.array([1557+1960*v[1],1344-1960*(v[0]-.04)])
    pts=np.array([top(q) for q in uv])
    c.polygon(pts,'#cce7e2'); c.line(np.vstack([pts,pts[0]]),SEA,2.5)
    pos=top(B['centroid_BU'][:2]); c.circle(pos,8,OCHRE,GOLD,3)
    for s in 'LR':
        for tag in ('heel','ball'):
            c.circle(top(P[tag+'.'+s][:2]),5,WHITE,SEA,3)
    c.txt(1557,1237,'前掌  ↑',20,SEA,False,'middle')
    c.txt(1325,1427,'仅积分四边面身体层，取均匀密度。',20,SOFT)
    c.txt(1325,1463,f'投影距支撑凸包最近边 {B["min_inward_distance_BU"]:.5f} BU。',20,SOFT)
    c.txt(1325,1498,'全身重心还需头、手和衣物的质量。',20,SOFT)
    c.line([(57,1569),(1845,1569)],RULE,2)
    for x,col,label in [(78,RUBY,'关节候选'),(327,SEA,'导向与支点'),(627,GOLD,'身体层形心'),(928,'#7db7b1','躯干和下肢代理'),(1318,'#83a7c4','肩臂与掌部代理')]:
        c.circle((x,1614),8,WHITE,col,4);c.txt(x+21,1614,label,23,BLUE,True)
    c.finish()
def hands():
    c=Diagram(1900,1470,'hand','左腕与持杖轴',
               'H02-S    /    五指中心线随实际形变场计算    /    同一行采用相同投影与尺度')
    arm=d['hands']['L']
    axis=np.array(arm['rod_axis_world']); ctr=np.array(arm['rod_center_world'])
    dorsal=np.array(arm['dorsal']); radial=np.array(arm['radial'])
    proximal=joints.unit(P['seam.L']-P['wrist.L'])
    r=arm['rod_radius_BU'];length=arm['rod_length_BU']
    pal=joints.unit(-dorsal+.42*radial-.25*proximal)
    basis=[]
    for direction in (pal,axis):
        up=joints.unit(proximal-direction*np.dot(direction,proximal))
        right=joints.unit(np.cross(up,direction))
        basis.append((right,up))
    cols={'little':'#8c7189','ring':'#528489','middle':'#3d668b','index':'#985367','thumb':'#b36421'}
    names=['小指','无名指','中指','食指','拇指']
    n=0
    for j,pose in enumerate(['open','half','rod']):
        midpoint=355+j*594
        c.box(midpoint-283,186,565,1002,LIGHT,20)
        c.txt(midpoint,229,['01   伸掌','02   半握','03   握杆'][j],29,INK,True,'middle')
        c.line([(midpoint-255,776),(midpoint+255,776)],RULE,2)
        data=d['left_hand_landmarks'][pose]
        for k,(right,up) in enumerate(basis):
            y=507 if k==0 else 995
            scale=3750 if k==0 else 3170
            center=ctr if k==0 else ctr
            def project(p):
                v=np.asarray(p)-center
                return np.stack([midpoint+scale*(v@right),y-scale*(v@up)],axis=-1)
            if j==0:c.txt(midpoint-252,286 if k==0 else 812,'掌前斜视' if k==0 else '沿杆轴观察',20,SOFT,True)
            if pose=='rod':
                if k==0:
                    a,b=project(ctr-axis*(length/2)),project(ctr+axis*(length/2))
                    offset=joints.unit(np.array([a[1]-b[1],b[0]-a[0]]))*r*scale
                    corners=np.array([a+offset,b+offset,b-offset,a-offset])
                    c.polygon(corners,'#e7d5b4')
                    c.line(np.vstack([corners,corners[0]]),'#a28858',2)
                    c.line([a,b],'#8f7446',2,True)
                else:
                    c.circle((midpoint,y),r*scale,'#e7d5b4','#a28858',2)
                    c.circle((midpoint,y),2,WHITE,'#8f7446',2)
            wrist=project(data['wrist']); palm=project(data['palm'])
            seam=project(P['seam.L'])
            c.line([seam,wrist,palm],BLUE,5)
            if k==0:
                c.circle(seam,6,SEA,SEA,2)
                c.circle(wrist,8,WHITE,INK,3)
                if j==0:
                    c.line([wrist,wrist+[48,0]],SOFT,1.8)
                    c.txt(wrist[0]+58,wrist[1],'腕中心',19,INK)
                    c.line([seam,seam+[48,0]],SEA,1.8)
                    c.txt(seam[0]+58,seam[1],'接续面',19,SEA)
            else:
                c.circle(seam,4,SEA,SEA,2); c.circle(wrist,5,WHITE,INK,3)
            for digit,col in cols.items():
                pts=project(data[digit])
                c.line([wrist if digit=='thumb' else palm,pts[0]],'#91a0ad',2.8)
                c.line(pts,col,5.8 if k==0 else 3.5)
                for idx,q in enumerate(pts):
                    rr=6 if k==0 else 4
                    c.circle(q,rr,col if idx==3 else WHITE,col,2.5)
            c.circle(palm,5.5,WHITE,INK,2.5)
    for i,(name,col) in enumerate(zip(names,cols.values())):
        x=120+i*349
        c.line([(x,1234),(x+41,1234)],col,5);c.circle((x+20,1234),6,WHITE,col,3)
        c.txt(x+59,1234,name,24,BLUE,True)
    c.line([(55,1273),(1846,1273)],RULE,2)
    c.txt(74,1321,f'腕中心至接续面中心    {arm["reference_to_wrist_BU"]:.6f} BU',24,INK,True)
    c.txt(710,1321,f'杆径    {2*r:.6f} BU',24,INK,True)
    c.txt(1230,1321,f'试杆长度    {length:.6f} BU',24,INK,True)
    c.txt(74,1380,'轴心  ('+',  '.join(f'{v:.6f}' for v in ctr)+')',23,BLUE)
    c.txt(922,1380,'轴向  ('+',  '.join(f'{v:+.6f}' for v in axis)+')',23,BLUE)
    c.txt(74,1428,'图中交叠为投影关系。掌内接触、指腹贴合与手套余量请核对握杆实渲和三角面测量。',21,SOFT)
    c.finish()
if __name__=='__main__':
    landmarks(sys.argv[1] if len(sys.argv)>1 else 'K')
    hands()
