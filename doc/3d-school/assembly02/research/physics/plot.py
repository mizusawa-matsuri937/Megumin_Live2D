"""A02 geometric station diagram. The source is high-resolution vertices and triangle indices."""
from audit import *
from PIL import Image,ImageDraw,ImageFont
from functools import lru_cache
import sys
def library():
    with tempfile.TemporaryDirectory(dir=Q) as t:
        p=Path(t)/'raster.dylib'
        subprocess.run(['clang++','-std=c++17','-O3','-dynamiclib',str(Q/'raster.cpp'),'-o',str(p)],check=True,cwd=Q)
        mod=C.CDLL(str(p))
    ptr=C.c_void_p
    mod.plot.argtypes=[ptr]*3+[C.c_int]*3+[ptr]*3
    mod.plot.restype=None
    return mod
LIB=library()
BW,BH=2580,1780
INK='#1B3046'; MUTED='#4D6175'; WHITE='#FFFFFF'; GRAY='#E6EDF4'; TEAL='#007873'; ROSE='#A53759'; GOLD='#AC6A20'
@lru_cache(maxsize=128)
def font(size,bold):
    return ImageFont.truetype('/System/Library/Fonts/STHeiti '+('Medium' if bold else 'Light')+'.ttc',size,index=1)
def title(x,y,s,size=32,fill=INK,bold=False,anchor='lm'):
    f=font(size,bold);page.text((x,y),s,font=f,anchor=anchor,fill=fill)
def line(p,q,c,w=2):page.line((p,q),fill=c,width=w)
def circle(x,y,r,c,edge=None,stroke=0):
    page.ellipse((x-r,y-r,x+r,y+r),fill=c,outline=edge,width=stroke)
def card(x,y,w,h):
    page.rounded_rectangle((x,y,x+w,y+h),radius=22,fill=WHITE)
def portions(patch):
    # Label taxonomy for the technical plate. No rendering substitution.
    for k in CLOTH:
        with np.load(W/f'body{k:02d}.npz') as data:
            v=data['v'];f=data['f'];mat=data['mat']
        mask=(v[:,2]>.805)&(abs(v[:,1])<.145)
        keep=mask[f].any(1)
        if k==1:keep &= mat!=22
        yield v,f[keep],np.full(keep.sum(),k,'i'),None
    for side,a,b,f,z,meta in mesh_source(patch):
        yield b,f,np.full(len(f),19 if side=='R' else 20,'i'),side
TONE=['f1f5fa','f6cfd7','000000','000000','000000','000000','d78369','e1a2af','c2614c','c65e48','8a5d26','f3c985','514555','b4516d','b2506b','ce6584','c7597b','cc872e','a67739','54424d','54424d']
TONE=np.array([tuple(bytes.fromhex(i)) for i in TONE],float)
class View:
    def __init__(self,mode,x,y,w,h):
        self.x=x;self.y=y;self.w=w;self.h=h;self.mode=mode
        self.scale=h/.163
        self.depth=np.full((h,w),-1.e10,'f');self.ids=np.zeros((h,w),'i');self.tilt=np.ones((h,w),'f')
    def project(self,v):
        x,y,z=v.T
        if self.mode=='R':qx,qz=x-.064,-y
        elif self.mode=='L':qx,qz=.064-x,y
        else:qx,qz=y,x
        return np.stack([qx*self.scale+self.w/2,(.965-z)*self.scale,qz*self.scale],1)
    def drawtri(self,v,f,ids,side):
        if side and self.mode!='F' and self.mode!=side:return
        p=self.project(v).astype('f',order='C');t=np.ascontiguousarray(f,dtype='i')
        LIB.plot(p.ctypes.data,t.ctypes.data,ids.ctypes.data,len(t), self.w,self.h,
                 self.depth.ctypes.data,self.ids.ctypes.data,self.tilt.ctypes.data)
    def img(self):
        color=TONE[self.ids]*np.where(self.ids[...,None]>0,.87+.13*self.tilt[...,None],1.)
        edges=np.zeros(self.ids.shape,bool)
        edges[:-1,:]|=self.ids[:-1,:]!=self.ids[1:,:]
        edges[:,:-1]|=self.ids[:,:-1]!=self.ids[:,1:]
        color[edges]*=.8
        return Image.fromarray(np.clip(color,0,255).astype('uint8'))
    def points(self,v):
        return self.project(np.array(v))[:,:2]+[self.x,self.y]
def nearest(rowset,group):
    return min((r for r in rowset if r['closest']==group),key=lambda i:i['distance_BU'])
def read(stem):
    s=json.loads((Q/(stem+'.json')).read_text())
    rows=list(csv.DictReader((Q/(stem+'.csv')).open()))
    return s,{k:[{t:v if t in ('side','closest') else float(v)for t,v in r.items()} for r in rows if r['side']==k]for k in 'RL'}
def draw_views(patch,s,rows):
    views=[]
    for i,(mode,txt) in enumerate([('R','角色右侧'),('F','正面'),('L','角色左侧')]):
        x=48+i*836
        card(x,171,812,855)
        subtitle='正前方在右' if mode=='R' else ('正前方在左' if mode=='L' else '画左为角色右侧')
        title(x+31,219,txt,36,INK,True)
        title(x+782,219,subtitle,26,MUTED,False,'rm')
        views.append(View(mode,x+22,267,768,727))
    for args in portions(patch):
        for V in views:V.drawtri(*args)
    for V in views:
        img.paste(V.img(),(V.x,V.y))
        for side in ('RL' if V.mode=='F' else V.mode):
            curve=V.points([[r['x'],r['y'],r['z']]for r in rows[side]])
            for a,b in zip(curve,curve[1:]):
                line(tuple(a),tuple(b),WHITE,4)
            for x,y in curve[::6]:
                circle(x,y,6,WHITE)
            circle(*curve[0],10,WHITE,INK,2)
            for group in ['shirt','shawl']:
                sample=nearest(rows[side],group)
                x,y=V.points([[sample['hair_p'+k]for k in 'xyz']])[0]
                circle(x,y,13,ROSE,WHITE,4)
                if V.mode!='F':
                    sign=-1 if V.mode=='R' else 1
                    name='粉衫' if group=='shirt' else '披肩'
                    end=x+sign*94
                    line((x+sign*14,y),(end,y),ROSE,3)
                    xx=end+sign*73
                    page.rounded_rectangle((xx-74,y-24,xx+74,y+24),radius=13,fill=WHITE)
                    title(xx,y,name+'近点',25,ROSE,True,'mm')
        if V.mode!='F':
            x=V.x+V.w-59 if V.mode=='R' else V.x+59
            y=V.y+100
            title(x,y-51,'重力',28,TEAL,True,'mm')
            line((x,y-10),(x,y+83),TEAL,5)
            page.polygon([(x-14,y+66),(x+14,y+66),(x,y+92)],fill=TEAL)
def detail(s,rows):
    sides=s['sides']
    card(48,1053,1174,581)
    title(79,1106,'与 D02 原鬓发比较',37,INK,True)
    title(1189,1106,'沿用工程单位 BU',26,MUTED,False,'rm')
    xs=[72,831,1186]
    for x,t in zip(xs,['测量项','角色右鬓','角色左鬓']):
        title(x,1181,t,30,MUTED,True,'rm' if x>100 else 'lm')
    check=json.loads((Q/'virtual_work.json').read_text())
    assert s['patch_sha256']==check['patch_sha256']
    formats=[('衣料分担的重量（静态估算）',lambda q,v:'%.1f%%'%(100*check['sides'][v[0]['side']]['vertical_cloth_support_fraction'])),
      ('发束中心线长度变化',lambda q,v:'%+.4f%%'%(100*(q['sections_96']['midline_ratio']-1))),
      ('体积变化',lambda q,v:'%+.5f%%'%(100*(q['volume_ratio']-1))),
      ('肩前粉衫最近间隙',lambda q,v:'%.7f'%nearest(v,'shirt')['distance_BU']),
      ('黄色披肩最近间隙',lambda q,v:'%.7f'%nearest(v,'shawl')['distance_BU']),
      ('发尖低于金扣中心',lambda q,v:'%.3f 个头高'%(-q['tip_to_clasp_z']/H))]
    for i,(key,func) in enumerate(formats):
        y=1248+i*62
        line((73,y-32),(1193,y-32),GRAY)
        title(xs[0],y,key,30,INK)
        for j,side in enumerate('RL'):
            title(xs[j+1],y,func(sides[side],rows[side]),31,TEAL if i in (3,4) else INK,True,'rm')
    card(1248,1053,1284,581)
    title(1284,1106,'从根部到发尖的衣料间隙',36,INK,True)
    for i,(txt,clr) in enumerate([('右鬓',TEAL),('左鬓',ROSE)]):
        x=2239+i*151
        line((x-18,1106),(x+13,1106),clr,5)
        title(x+26,1106,txt,27,clr,True)
    title(1285,1165,'越靠近下方，发束越贴近衣料。横向沿发长，纵向为对数间距。',28,MUTED)
    left,right,top,bottom=1462,2469,1227,1516
    X=lambda s:left+(right-left)*s
    Y=lambda d:bottom-(bottom-top)*np.log(d/.0001)/np.log(300)
    for d in [.03,.01,.003,.001,.0003,.0001]:
        line((left,Y(d)),(right,Y(d)),GRAY,3)
        title(left-26,Y(d),'%.4f'%d,25,MUTED,False,'rm')
    for xx in [0,.25,.5,.75,1.]:
        line((X(xx),top),(X(xx),bottom),GRAY)
        title(X(xx),bottom+42,['根部','25%','50%','75%','发尖'][int(4*xx)],25,MUTED,False,'mm')
    for side,clr in [('R',TEAL),('L',ROSE)]:
        q=rows[side]
        coords=[(X(i['arc_BU']/q[-1]['arc_BU']),Y(i['distance_BU']))for i in q]
        for a,b in zip(coords,coords[1:]):line(a,b,clr,4)
        for x,y in coords:circle(x,y,5,clr)
        for g in ['shirt','shawl']:
            r=nearest(q,g)
            circle(*coords[int(r['index'])],10,clr,WHITE,3)
def main(stem,patch,target):
    global img,page
    s,r=read(stem)
    assert sha(patch)==s['patch_sha256']
    img=Image.new('RGB',(BW,BH),'#F2F5FA');page=ImageDraw.Draw(img)
    line((54,39),(54,97),ROSE,9)
    title(80,68,'双鬓发的下垂与肩部贴靠',54,INK,True)
    title(2525,68,'A02   /   静态形态复核',36,ROSE,True,'rm')
    title(54,135,'按实际三角面正交投影。白线追踪发束中心，红点标出与粉衫、披肩最近的位置。',30,MUTED)
    draw_views(patch,s,r)
    detail(s,r)
    title(56,1684,'肩前粉衫与披肩共同提供支撑，发尖向金扣两侧收拢。两侧发根固定，接触处留有微小间隙。',30,INK,True)
    title(56,1732,'每侧取 96 个截面核对发长，分 48 段测量衣料间隙。重量分配取决于当前弯曲刚度和静态姿势，尚未验证动态摆动。',28,MUTED)
    img.save(target)
if __name__=='__main__':
    main(sys.argv[1],Path(sys.argv[2]),Q/sys.argv[3])
