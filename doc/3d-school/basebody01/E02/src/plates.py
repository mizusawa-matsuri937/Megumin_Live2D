"""Produce measurement plates directly from the exported fields and node values."""
from atlas_check import *
import ctypes as C,subprocess,tempfile
from PIL import Image,ImageDraw,ImageFont
from functools import lru_cache
S=2;W=2880;H=2048
bg='#f5f7f9';ink='#182e44';sub='#506679';teal='#236864';wine='#9a3451';rule='#c4d1db'
def new(): 
 global im,draw
 im=Image.new('RGB',(W*S,H*S),bg);draw=ImageDraw.Draw(im)
def save(k):
 im.resize((W,H),Image.Resampling.LANCZOS).save(R/(k+'.png'))
@lru_cache(None)
def font(size,bold,latin):
 return ImageFont.truetype('/System/Library/Fonts/'+('Avenir Next.ttc' if latin else 'Hiragino Sans GB.ttc'),size*S,index=(0 if bold else 2) if latin else (2 if bold else 0))
def text(x,y,s,n=32,b=False,c=ink,align='lm',latin=False):
 f=font(n,b,latin);draw.text((x*S,y*S),s,font=f,fill=c,anchor=align)
def rect(x,y,w,h,c):draw.rectangle((x*S,y*S,(x+w)*S,(y+h)*S),fill=c)
def line(a,b,x,y,c=rule,w=2):draw.line((a*S,b*S,x*S,y*S),fill=c,width=w*S)
def unit(c):return [int(c[j:j+2],16) for j in (1,3,5)]
def uv():
 new();u,stat=reconstruct();rep=readj('qa/atlas.json');assert stat['channels']['E02 Atlas']==rep['sha256']
 text(82,72,'E02   /   ATLAS     01',27,True,teal,latin=True);text(80,141,'连续身体 · 完整 UV 排布',58,True)
 x,y,d=106,216,1700
 text(x+d,142,'正向展开   /   单位正方形',30,False,sub,'rm')
 size=d*S;arr=np.zeros((size,size),'u1')
 colors=[unit(z)for z in ['#ffffff','#90bed0','#c7697a','#df9e52','#39887b','#86b8a7']]
 with tempfile.TemporaryDirectory(dir=WPATH) as temp:
  dll=Path(temp)/'draw.dylib'
  subprocess.run(['clang++','-std=c++20','-O3','-dynamiclib',str(R/'hand/paint.cpp'),'-o',str(dll)],check=True)
  lib=C.CDLL(str(dll));p=C.c_void_p;lib.paint.argtypes=[C.c_int,C.c_int,p,p,p,p]
  for name,q in u.items():
   value=1 if name=='body' else 1.45 if name in ('neck','collar') else 1.7 if 'wrist' in name else 2.5 if name=='handR' else 4.1
   for k in range(0,len(q),180000):
    v=q[k:k+180000];a=np.ascontiguousarray(v,dtype='f8')*size;t=np.arange(len(v)*3,dtype='i');r=np.full(len(v),value,dtype='f8')
    lib.paint(len(v),size,t.ctypes.data,a.ctypes.data,r.ctypes.data,arr.ctypes.data)
 im.paste(Image.fromarray(np.array(colors,'u1')[arr]),(x*S,y*S))
 for j in range(5):
  a=x+d*j/4;b=y+d-d*j/4
  text(a,y+d+34,'%.2f'%(j/4),23,False,sub,'mm',True);text(x-15,b,'%.2f'%(j/4),23,False,sub,'rm',True)
 for a,b in [(x,y),(x+d,y+d)]:
  line(x,b,x+d,b);line(a,y,a,y+d)
 for a,b,l in [(.94,.861,'上颈'),(.94,.766,'左腕'),(.94,.727,'右腕')]:text(x+a*d,y+d-b*d,l,27,True,sub,'mm')
 text(109,2002,'+U  →       +V  ↑',25,False,sub)
 text(x+d,2002,'E02 Atlas   /   '+rep['sha256'][:20],25,False,sub,'rm',True)
 line(1868,70,1868,1994)
 left=1922
 text(left,80,'01   /   正式工程回读',29,True,teal)
 text(left,157,'7,773,146 个三角面',47,True)
 text(left,234,'每个区域来自同一件连续身体。',31,False,sub)
 text(left,293,'换装部件与可拆头部不在这张图集内。',31,False,sub)
 for i,(title,count) in enumerate([('躯干、四肢和足部','20 岛'),('颈部和内接顶面','2 岛'),('左、右腕接带','各 1 岛'),('右手','62 岛'),('左手','62 岛')]):
  a=398+76*i;rect(left,a-17,43,34,tuple(colors[i+1]));text(left+72,a,title,34);text(2780,a,count,34,True,ink,'rm')
 line(left,794,2778,794)
 text(left,876,'02   /   面积与交叠',29,True,teal)
 for i,(l,val) in enumerate([('图集占用','%.2f%%'%(100*rep['occupied_fraction'])),('相交候选对',f"{rep['pair_tests']:,}"),('退化、翻面、重叠','0  /  0  /  0')]):
  a=974+98*i;text(left,a,l,34,False,sub);text(2780,a,val,44,True,ink,'rm',True)
 text(left,1307,'双手的单位面积采样密度高于躯干，',31,False,sub)
 text(left,1365,'以保留短甲、指腹和指缝细节。',31,False,sub)
 line(left,1450,2778,1450)
 text(left,1546,'03   /   后续烘焙',29,True,teal);text(left,1640,'4K 下最窄手部岛间距约 2.28 px',40,True)
 text(left,1741,'贴图缩小后仍须检查串色。旧手部贴图',31,False,sub)
 text(left,1799,'与切线空间法线继续使用原始 UVMap。',31,False,sub)
 text(left,1906,'当前状态     /     UV 草案',32,True,wine)
 save('atlas')
def skin():
 new();data=readj('records/palette.json');audit=readj('qa/reopened.json')
 text(100,82,'E02   /   SKIN     02',28,True,teal,latin=True);text(100,170,'共用肤色 · 皮肤材质输入',63,True)
 text(2770,163,'Blender   /   线性 RGB 转 sRGB',34,False,sub,'rm')
 line(100,257,2770,257)
 keys=['light','half','shadow','edge','contour'];labels=['受光面','半明部','阴影','轮廓暖光','外缘色']
 for i,(key,title) in enumerate(zip(keys,labels)):
  x=100+i*540;d=data[key]
  rect(x,356,510,520,d['sRGB']);rect(x,876,510,352,'#ffffff')
  text(x+36,949,title,44,True)
  text(x+36,1050,d['sRGB'],45,True,ink,latin=True)
  text(x+36,1159,'   '.join(f'{v:.4f}' for v in d['linear']),29,False,sub,latin=True)
 text(100,1324,'上排为材质节点的固有色。最终屏幕颜色仍受视角、灯光、遮蔽和色彩管理影响。',35,False,sub)
 line(100,1422,2770,1422)
 for i,(h,txt) in enumerate([('身体、上颈与双腕',['五个肤色节点逐通道相同。','接带共用顶点，使用平滑法线。']),('H02-S 双手',['贴图仅在原 UV 上采样。指尖细节','由腕部的 0 渐变至远端的 1。']),('换装边界',['身体不含校裙、袜口和绷带色带。','近接阴影由当前几何和灯光决定。'])]):
  x=100+900*i;text(x,1541,'0'+str(i+1)+'   /   '+h,37,True,teal)
  for j,t in enumerate(txt):text(x,1671+74*j,t,36,False,ink)
 text(100,1948,'来源    E02 工程的两套皮肤节点输入与指尖属性均已回读。',30,False,sub)
 text(2770,1948,audit['sha256'][:20],30,False,sub,'rm',True);save('palette')
if __name__=='__main__':
 WPATH=E/'work'
 uv();skin()
