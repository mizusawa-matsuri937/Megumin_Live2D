"""Draw four exact triangle cuts from the same transformed mesh used for the BVH check."""
from pathlib import Path
from functools import lru_cache
import argparse,json
import numpy as np
from PIL import Image,ImageDraw,ImageFont

ROOT=Path(__file__).resolve().parent
WORK=ROOT.parents[1]/'work'
PAL={'hair':'#4A3443','shirt':'#AC6D96','tie':'#E2826D','cord':'#AA244F','cape':'#C58716','edge':'#6E7E94','metal':'#92582B','tab':'#7F5CCA'}
INDEX={1:'shirt',6:'tie',7:'shirt',8:'tie',9:'tie',10:'metal',11:'cape',12:'edge',13:'cord',14:'cord',15:'tab',16:'tab',17:'metal',18:'metal'}
FG='#243143';BG='#F0F4F8';TEXT='#50637A';ACCENT='#007475';GUIDE='#DDE6EE'; ink='#E6F5F2'
SS=2
@lru_cache(None)
def font(size,bold=False):
    return ImageFont.truetype('/System/Library/Fonts/STHeiti '+('Medium' if bold else 'Light')+'.ttc',size*SS)
def text(x,y,s,n=28,c=FG,anchor='lm',bold=False):
    draw.text((round(x*SS),round(y*SS)),s,font=font(n,bold),fill=c,anchor=anchor)
def rect(x,y,w,h,c='white',r=24):
    draw.rounded_rectangle((x*SS,y*SS,(x+w)*SS,(y+h)*SS),radius=r*SS,fill=c)
def line(x,y,x2,y2,c,w=2):
    draw.line((x*SS,y*SS,x2*SS,y2*SS),fill=c,width=round(w*SS))
def disk(x,y,r,c):
    draw.ellipse(((x-r)*SS,(y-r)*SS,(x+r)*SS,(y+r)*SS),fill=c)

def realcut(v,f,P,n):
    """Exact linear interpolation of two crossed edges, excluding coplanar faces."""
    d=(v-P)@n
    sg=d>=0
    mask=sg[f]
    t=f[mask.any(1)&~mask.all(1)]
    if not len(t):return np.empty((0,2,3))
    a=t.ravel()
    b=t[:,[1,2,0]].ravel()
    q=sg[a]!=sg[b]
    a,b=a[q],b[q]
    k=d[a]/(d[a]-d[b])
    return (v[a]+k[:,None]*(v[b]-v[a])).reshape(-1,2,3)

def meshes(body,M,neck,locks):
    with np.load(WORK/'head.npz')as d:
        v=d['v'].astype('f8')
        with np.load(locks) as patch:
            idx=np.searchsorted(d['ids'],patch['ids'])
            assert np.array_equal(d['ids'][idx],patch['ids'])
            v[idx]=patch['v']
        v=v@M[:3,:3].T+M[:3,3]
        f=d['f']
    yield v,f,'hair'
    del v,f
    for i,name in INDEX.items():
        with np.load(body/('body%02d.npz'%i)) as d:
            v=d['v'].astype('f8')
            if i==1:
                with np.load(neck) as patch:
                    idx=np.searchsorted(d['ids'],patch['ids'])
                    assert np.array_equal(d['ids'][idx],patch['ids'])
                    v[idx]=patch['v']
            yield v,d['f'],name

class Plot:
    def __init__(self,box,P,u,v,dx,dz):
        self.x,self.y,self.w,self.h=box
        self.P=np.asarray(P)
        self.uv=np.stack([u,v])
        self.n=np.cross(u,v)
        self.sc=min(self.w/dx,self.h/dz)
        self.buffer=Image.new('RGB',(self.w*SS,self.h*SS),'#F9FBFD')
        self.pen=ImageDraw.Draw(self.buffer)
        self.shift=np.asarray([self.w/2,self.h/2])
        self.grid()
    def grid(self):
        step=(.001 if self.sc>40000 else .005 if self.sc>12000 else .01)*self.sc
        for a in range(-12,13):
            x=(self.w/2+a*step)*SS; y=(self.h/2+a*step)*SS
            self.pen.line((x,0,x,self.h*SS),fill=GUIDE,width=SS)
            self.pen.line((0,y,self.w*SS,y),fill=GUIDE,width=SS)
    def xy(self,point):
        return ((point-self.P)@self.uv.T)*self.sc+self.shift
    def render(self,v,f,label):
        a=self.xy(realcut(v,f,self.P,self.n))*SS
        w=int((3.8 if label=='hair' else 3.1)*SS)
        for x,y,x2,y2 in a.reshape(-1,4):
            if max(x,x2)<0 or min(x,x2)>self.w*SS or max(y,y2)<0 or min(y,y2)>self.h*SS:continue
            self.pen.line((x,y,x2,y2),fill=PAL[label],width=w)
            self.pen.ellipse((x-w/2,y-w/2,x+w/2,y+w/2),fill=PAL[label])
    def paste(self,span):
        canvas.paste(self.buffer,(self.x*SS,self.y*SS))
        x=self.x+20;y=self.y+self.h-23;d=span*self.sc
        rect(x-8,y-27,int(d+153),44,'white',12)
        line(x,y,x+d,y,TEXT,3)
        for k in (0,d):line(x+k,y-7,x+k,y+7,TEXT,3)
        text(x+d+12,y-3,f'{span:.3f} BU',21,TEXT)
    def annotate(self,a,b):
        x1,y1=self.xy(a)+[self.x,self.y];x2,y2=self.xy(b)+[self.x,self.y]
        line(x1,y1,x2,y2,ACCENT,4)
        for x,y in ((x1,y1),(x2,y2)):
            disk(x,y,7,'white');disk(x,y,5,ACCENT)
        x=(x1+x2)/2;y=(y1+y2)/2
        line(x,y,x+70,y-85,ACCENT,2)
        rect(x+66,y-109,199,47,ink,10)
        text(x+165,y-86,f'{np.linalg.norm(a-b):.7f} BU',24,ACCENT,'mm',True)

def make(data,body,dst,neck=ROOT.parent/'neck'/'patch.npz',locks=ROOT.parent/'locks'/'patch.npz'):
    import hashlib
    for key,path in [('sha256_patch',neck),('sha256_locks',locks)]:
        assert hashlib.file_digest(path.open('rb'),'sha256').hexdigest()==data[key]
    global canvas,draw
    W,H=2300,1670
    canvas=Image.new('RGB',(W*SS,H*SS),BG);draw=ImageDraw.Draw(canvas)
    text(62,67,'双鬓发与校服的实际间隙',50,FG,bold=True)
    text(2230,68,'A02    /    三角网格截面      ·      静态正姿',29,TEXT,'rm')
    for i,(k,name) in enumerate([('hair','鬓发'),('shirt','校服'),('tie','领带'),('cape','黄色披肩'),('edge','内贴边'),('cord','莓红编绳'),('metal','胸扣'),('tab','垂带')]):
        x=67+i*272
        line(x,139,x+43,139,PAL[k],7)
        text(x+59,139,name,28,TEXT)
    q=data['static']
    planes=[];labels=[]
    z0=min(q[s]['braid_a']['point_a'][2] for s in ('R','L'))+.0014
    z1=q['L']['host']['point_a'][2]
    for idx,(desc,z) in enumerate([('金扣与发尾',z0),('肩前衣料与发束',z1)]):
        x=50+idx*1115
        rect(x,195,1085,611)
        text(x+32,249,desc,36,bold=True)
        text(x+1050,248,f'横切     Z = {z:.6f} BU',26,TEXT,'rm')
        centre=.093 if idx==0 else .068
        planes.append(Plot((x+26,290,1033,447),[centre,0,z],[0,1,0],[1,0,0],.125 if idx==0 else .172,.053 if idx==0 else .074))
        text(x+35,767,'角色右侧',23,TEXT)
        text(x+543,767,'下方朝向角色正前方  ( +X )',23,TEXT,'mm')
        text(x+1052,767,'角色左侧',23,TEXT,'rm')
    for idx,(s,name) in enumerate([('R','右鬓发'),('L','左鬓发')]):
        x=50+idx*743
        rect(x,833,714,700)
        text(x+32,889,name+'与肩前衣料',34,bold=True)
        text(x+682,888,'沿最近点连线竖切',24,TEXT,'rm')
        r=q[s]['host']
        a,b=np.asarray(r['point_a']),np.asarray(r['point_b'])
        u=a-b;u[2]=0;u=u/np.linalg.norm(u)
        P=(a+b)/2
        P[2]+=.00055
        planes.append(Plot((x+26,940,662,506),P,u,[0,0,-1],.008,.006))
        labels.append((a,b))
        text(x+32,1486,'后方',24,TEXT)
        text(x+682,1486,'前方',24,TEXT,'rm')
        text(x+357,1486,f'水平轴与 +X 夹角 {np.rad2deg(np.arctan2(u[1],u[0])):+.1f}°',24,TEXT,'mm')
    for v,f,mat in meshes(body,np.asarray(data['matrix']),neck,locks):
        for p in planes:p.render(v,f,mat)
    for i,p in enumerate(planes):
        p.paste(.01 if i<2 else .001)
        if i>=2:p.annotate(*labels[i-2])
    x=1536
    rect(x,833,714,700)
    text(x+32,889,'三维最近距离',34,bold=True)
    text(x+680,891,'单位  BU',24,TEXT,'rm')
    text(x+32,971,'相邻部件',26,TEXT)
    for off,name in [(413,'角色右鬓发'),(673,'角色左鬓发')]:text(x+off,971,name,26,TEXT,'rm')
    line(x+32,1008,x+680,1008,GUIDE)
    for j,(part,name) in enumerate([('host','衣身'),('braid_a','编绳'),('shawl','披肩'),('clasp','胸扣'),('tie','领带'),('collar','翻领')]):
        y=1052+61*j
        text(x+32,y,name,27)
        for s,off in [('R',413),('L',673)]:
            d=q[s][part]['distance_BU']
            if part=='braid_a':d=min(d,q[s]['braid_b']['distance_BU'])
            text(x+off,y,f'{d:.7f}',28,ACCENT if not j else FG,'rm',not j)
    rect(x+30,1405,651,80,ink,16)
    hits=sum(r['contacts'] for s in ('R','L') for name,r in q[s].items() if name!='neck')
    text(x+355,1445,f'双鬓发与服装相交的三角形对数     {hits}',28,ACCENT,'mm',True)
    text(58,1595,'上图为两道水平切片。下图通过鬓发与肩前粉衫各自的最近点。表内数值取自三维网格，图中曲线仅显示切面上的轮廓。',29,TEXT)
    canvas.resize((W,H),Image.Resampling.LANCZOS).save(dst)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('json',type=Path)
    p.add_argument('--body',type=Path,default=WORK)
    p.add_argument('--neck',type=Path,default=ROOT.parent/'neck'/'patch.npz')
    p.add_argument('--locks',type=Path,default=ROOT.parent/'locks'/'patch.npz')
    p.add_argument('--out',type=Path,default=ROOT/'sections.png')
    args=p.parse_args()
    make(json.loads(args.json.read_text()),args.body,args.out,args.neck,args.locks)
