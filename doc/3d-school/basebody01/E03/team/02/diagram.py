"""Technical drawing projected from the FK table; no character images."""
from pathlib import Path
from html import escape
import json
import numpy as np
from PIL import Image,ImageDraw,ImageFont
D=Path(__file__).resolve().parent
table=json.loads((D/'bones.json').read_text())
bones={b['name']:b for b in table}
turns=json.loads((D/'transport.json').read_text())['rolls']
W,H,S=2048,1440,2
ink='#272834'; dim='#656571'; rule='#DEDDE4'; paper='#FFFFFF'
red='#96304A'; blue='#305B8F'; teal='#126660'; gold='#B0751F'
axes=['#D54456','#188B67','#3177D4']
img=Image.new('RGB',(W*S,H*S),paper)
draw=ImageDraw.Draw(img)
svg=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}"><rect width="100%" height="100%" fill="white"/>']
def pt(x,y):return (round(x*S),round(y*S))
def line(points,c=dim,w=2):
    draw.line([pt(*p) for p in points],fill=c,width=round(S*w),joint='curve')
    svg.append('<polyline points="'+' '.join(f'{x:.3f},{y:.3f}' for x,y in points)+f'" fill="none" stroke="{c}" stroke-width="{w}" stroke-linecap="round" stroke-linejoin="round"/>')
def dot(P,r,c):
    x,y=P
    draw.ellipse([pt(x-r,y-r),pt(x+r,y+r)],fill=c)
    svg.append(f'<circle cx="{x:.3f}" cy="{y:.3f}" r="{r}" fill="{c}"/>')
def text(x,y,s,size=25,c=ink,weight='medium',right=False):
    mono=weight=='mono'
    f='/System/Library/Fonts/'+('Monaco.ttf' if mono else 'STHeiti Medium.ttc' if weight=='medium' else 'STHeiti Light.ttc')
    font=ImageFont.truetype(f,size*S,index=0 if mono else 1)
    draw.text(pt(x,y),s,anchor='rs' if right else 'ls',font=font,fill=c)
    family='SFMono-Regular,Monaco,monospace' if mono else 'PingFang SC,Heiti SC,sans-serif'
    svg.append(f'<text x="{x}" y="{y}" text-anchor="{"end" if right else "start"}" fill="{c}" font-family="{family}" font-weight="{500 if weight=="medium" else 400}" font-size="{size}">{escape(s)}</text>')
def proj(center,offset,scale,lateral):
    lateral=np.array(lateral,float)
    lateral/=np.linalg.norm(lateral)
    up=np.array([0,0,1.])
    return lambda xyz: np.array(center)+scale*np.array([lateral@(np.array(xyz)-offset),-up@(np.array(xyz)-offset)])
def skeleton(project,targets,thick=6,axis=None):
    for b in targets:
        if b['name']=='twist.L' or b['name']=='twist.R':continue
        a=project(b['head'])
        z=project(b['tail'])
        if b['parent'] and not b['connected'] and not b['name'].startswith(('thigh','clavicle','scapula','hair','toe')):
            p=bones[b['parent']]
            if p in targets and np.linalg.norm(np.array(p['tail'])-b['head'])<.04:
                line([project(p['tail']),a],rule,2)
        color=teal if b['name'].endswith('.L') else blue if b['name'].endswith('.R') else ink
        if b['group'] in ('helper','hair'):color=gold
        if not b['deform']:color=dim
        w=thick*(.42 if b['group']=='hand' else .55 if not b['deform'] else 1.)
        line([a,z],color,w)
        dot(a,w*.8,color)
        dot(a,w*.35,paper)
        dot(z,w*.4,color)
    if axis:
        for n,L in axis.items():
            b=bones[n]; p=np.array(b['head'])
            for i,d in enumerate(b['axes_xyz']):
                a=project(p);q=project(p+np.array(d)*L)
                line([a,q],axes[i],3.5)
                dot(q,4,axes[i])
            dot(project(p),4.8,ink)
            dot(project(p),2.4,paper)
def call(project,name,x,y,s):
    a=project(bones[name]['head'])
    left=a[0]<x
    B=(x-12 if left else x+12,y-8)
    line([a,(B[0]+(a[0]-B[0])*.27,y-8),B],'#ACACBA',1.5)
    text(x,y,s,20,ink,'mono',not left)
text(68,72,'E03   /   02',26,red,'mono')
text(285,73,'全身临时骨架与局部轴',42)
text(1972,66,'FK    ·    95 根骨    /    66 变形    /    2 控制    /    27 参考',25,dim,right=True)
line([(66,112),(1980,112)],rule)
text(70,172,'01   正交投影',28,red)
text(70,211,'骨头为圆点，连线为骨轴。两侧保留各自的关节中心。',22,dim,'light')
front=proj((388,1286),(0,0,0),855,(0,1,0))
side=proj((851,1286),(.032,0,0),855,(1,0,0))
for i in range(12):
    z=i*.1
    y=1286-z*855
    line([(136,y),(1094,y)],'#ECECF2',1.5)
    text(121,round(y+6),f'{z:.1f}',18,dim,'mono',True)
text(122,302,'BU',19,dim,'mono',True)
line([(1130,140),(1130,1317)],rule,1.5)
core=[b for b in table if b['deform']]
skeleton(front,core)
skeleton(side,[b for b in core if not b['name'].endswith('.R')],axis={'neck_lower':.04,'forearm.L':.055,'thigh.L':.06,'shin.L':.06,'foot.L':.05})
for projf,n,x,y,s in [
    (front,'head',300,414,'head'),(front,'hair.L',473,390,'hair.L'),
    (front,'upper_arm.R',269,491,'upper_arm.R'),(front,'forearm.L',557,623,'forearm.L'),
    (front,'hand.R',163,732,'hand.R'),(front,'thigh.L',467,903,'thigh.L'),
    (front,'shin.R',286,982,'shin.R'),(front,'foot.L',502,1213,'foot.L'),
    (side,'neck_lower',925,467,'neck_lower'),(side,'chest',944,571,'chest'),
    (side,'lumbar',935,664,'lumbar'),(side,'pelvis',963,749,'pelvis'),
    (side,'shin.L',936,988,'shin.L'),(side,'toes.L',957,1241,'toes.L')]:
    call(projf,n,x,y,s)
text(323,1340,'正面   +Y →',23,ink)
text(776,1340,'左侧   +X →',23,ink)
text(1170,172,'02   左腕与五指',28,red)
text(1170,211,'肘腕同轴分摊扭转。腕掌沿前臂连续传递局部架。',22,dim,'light')
p=np.array(bones['palm.L']['head'])
hand=proj((1470,537),p,3660,(.51,-.86,0))
targets=[b for b in table if b['name'].endswith('.L') and (b['group']=='hand' or b['name'].split('.')[0] in ('hand','palm'))]
shaft=np.array(bones['hand.L']['head'])
e=np.array(bones['forearm.L']['head'])
line([hand(.73*shaft+.27*e),hand(shaft)],teal,7)
skeleton(hand,targets,thick=10,axis={'hand.L':.017,'index.01.L':.013,'thumb.01.L':.011})
for n,x,y,s in [('hand.L',1597,380,'hand.L'),('palm.L',1646,522,'palm.L'),('thumb.01.L',1653,600,'thumb.01.L'),('index.02.L',1624,687,'index.02.L'),('middle.03.L',1608,765,'middle.03.L'),('pinky.01.L',1310,531,'pinky.01.L')]:
    call(hand,n,x,y,s)
for x,c,s in zip((1174,1413,1672),axes,('X   横轴','Y   沿骨指向','Z   连续参考轴')):
    dot((x+10,828),7,c); text(x+30,836,s,21)
line([(1170,870),(1980,870)],rule)
text(1170,929,'03   弯曲方向与父级',28,red)
text(1170,978,'局部 X 方向由右手系确定，屈曲角另按关节功能轴换算。',22,dim,'light')
text(1170,1021,'直接沿用定位架时，左腕与前臂相差约 146°，髋膝近 180°。',22,dim,'light')
text(1170,1064,'平行移动消除分支内的附加滚转，保留膝后屈与肘前屈。',22,dim,'light')
for i,(title,chain) in enumerate([
    ('中轴','world > root > pelvis > lumbar > spine'),
    ('上身','chest > upper_chest > neck_lower > neck_upper > head'),
    ('手臂','clavicle > upper_arm > forearm > hand > palm'),
    ('下肢','pelvis > thigh > shin > foot > ball > toes')]):
    y=1132+51*i
    text(1170,y,title,22,teal)
    text(1250,y,chain,19,ink,'mono')
line([(66,1372),(1980,1372)],rule)
text(69,1415,'工程辅助图    /    基于 E03 静止骨表投影，省略部分参考骨、控制骨和重合骨。局部轴为二维投影，轴长随视角缩短。',20,dim,'light')
text(1972,1414,'N01   ·   bones.json',19,red,'mono',True)
svg.append('</svg>')
(D/'axes.svg').write_text('\n'.join(svg))
img.resize((W,H),Image.Resampling.LANCZOS).save(D/'axes.png')
