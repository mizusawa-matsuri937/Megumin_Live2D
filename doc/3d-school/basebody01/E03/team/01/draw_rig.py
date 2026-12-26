"""Project real edit-bone head/tail coordinates and draw the FK parent graph."""
from plates import *
import numpy as np
from collections import Counter
from math import cos,sin,radians
from hashlib import sha256

path=HERE.parent/'02/bones.json'
bones=json.loads(path.read_text())
index={rec['name']:rec for rec in bones}
def col(name):
    v=index[name]; g=v['group']
    if g=='control': return '#914a9b'
    if g=='reference':return '#837d94'
    if g=='helper':return ochre
    if g=='hair':return '#385999'
    if g=='trunk':return ink
    return teal if name.endswith('.L') else red
def projection(yaw=0,pitch=0):
    y,p=radians(yaw),radians(pitch)
    return np.array([[-sin(y),cos(y),0],[-sin(p)*cos(y),-sin(p)*sin(y),cos(p)],[cos(p)*cos(y),cos(p)*sin(y),sin(p)]])
def bone(a,c,color,w=5,stud=True):
    a=np.array(a); c=np.array(c)
    u=c-a; ll=np.linalg.norm(u)
    if ll<2:dot(*a,w,color);return
    v=np.array([-u[1],u[0]])/ll*min(ll*.15,w)
    u*=.18
    poly([a,a+u+v,c,a+u-v],color)
    line(*a,*c,color,min(w*.6,2.4))
    if stud:
        dot(*a,w*.8,color)
        if w>4:dot(*a,w*.36,paper)
        dot(*c,w*.5,color)
def rig():
    counts=Counter(k['group'] for k in bones)
    assert set(index)=={name[:-2]+'.R' if name.endswith('.L') else name[:-2]+'.L' if name.endswith('.R') else name for name in index}
    for name,v in index.items():
        if name.endswith('.L'):
            r=index[name[:-2]+'.R']
            assert v['parent'].replace('.L','.R')==r['parent']
    header('全身骨架与控制关系',2,'FK   /   PARENT GRAPH','骨表投影    ·    左右名称成对展示    ·    绑定试验')
    rect(48,148,790,1240,paper,24);rect(860,148,1212,1240,paper,24)
    label(90,209,'中性位',31,ink,True)
    label(793,208,'正面向角色右侧偏 22°，俯视 5°',21,soft,False,'r')
    P=projection(-22,5)
    def xy(a):
        vec=P@np.asarray(a)
        return np.array([420+vec[0]*917,1329-vec[1]*917])
    def order(v):
        return -4 if v['group']=='helper' else (P@np.array(v['head']))[2]
    for v in bones:
        if v['parent'] and not v['connected'] and v['group'] in ('leg','hair','hand','arm'):
            a=xy(index[v['parent']]['tail']); b=xy(v['head'])
            steps=max(1,int(np.linalg.norm(a-b)/10))
            for k in range(steps):
                line(*(a+(b-a)*k/steps),*(a+(b-a)*(k+.5)/steps),muted,1.6)
    for v in sorted(bones,key=order):
        n=v['name']; color=col(n);g=v['group']
        w={'trunk':11,'arm':8,'helper':11,'leg':9,'reference':3.4,'hand':3.3,'control':11,'hair':5}[g]
        h,t=xy(v['head']),xy(v['tail'])
        bone(h,t,color,w)
    def point(name,title,x,y,align):
        v=index[name];p=xy((np.array(v['head'])+v['tail'])*.5)
        u=x+10 if align=='r' else x-10
        line(*p,u,y,muted,1.6)
        dot(*p,3.3,col(name))
        label(x,y,title,21,col(name),True,align)
    for e in [('head','head',593,314,'l'),('hair.R','hair.R',286,429,'r'),
              ('neck_lower','neck_lower',599,451,'l'),('scapula.R','scapula.R',272,513,'r'),
              ('clavicle.L','clavicle.L',616,516,'l'),('upper_arm.L','upper_arm.L',615,596,'l'),
              ('chest','chest',274,610,'r'),('twist.R','twist.R',205,700,'r'),('forearm.L','forearm.L',653,722,'l'),
              ('hand.R','hand.R',176,797,'r'),('pelvis','pelvis',254,900,'r'),
              ('thigh.L','thigh.L',649,932,'l'),('shin.R','shin.R',261,1120,'r'),
              ('foot.L','foot.L',625,1263,'l'),('root','root',655,1311,'l'),('world','world',253,1327,'r')]:
        point(*e)
    label(904,212,'父子层级',31,ink,True)
    n=sum(v['deform'] for v in bones)
    label(2028,211,f'{len(bones)} 根骨骼     /     {n} 变形     /     {len(bones)-n} 控制与参考',24,ink,True,'r')
    label(903,268,'中轴',21,soft,True)
    label(1215,268,'每侧上肢、五指与鬓发',21,soft,True)
    label(1744,268,'每侧腿足',21,soft,True)
    for x in (904,1214,1744):line(x,297,x+(263 if x!=1214 else 477),297,faint)
    def tree(x,y,seq,dy,step=20):
        placed={}
        for name in seq:
            v=index[name];parent=v['parent'];depth=0;pp=parent
            while pp in placed:
                depth+=1;pp=index[pp]['parent']
            pos=x+depth*step
            if parent in placed:
                px,py=placed[parent]
                line(px,py+8,px,y,muted,1.3)
                line(px,y,pos,y,muted,1.3)
            placed[name]=(pos,y)
            dot(pos,y,6,col(name));label(pos+16,y,name,22,col(name),True,'l',True)
            y+=dy
    axial=[v['name'] for v in bones if not v['name'].endswith(('.L','.R'))]
    tree(907,336,axial,53,12)
    label(901,941,'左右成对',22,ink,True)
    label(901,986,'图表列出 .L，右侧',21,soft)
    label(901,1020,'对应后缀为 .R。',21,soft)
    label(901,1082,'同级缩进表示',21,soft)
    label(901,1116,'同一层深度。',21,soft)
    label(1214,338,'接 upper_chest',21,soft)
    arm=['clavicle.L','scapula.L','upper_arm.L','forearm.L','twist.L','hand.L','palm.L']
    tree(1221,386,arm,43,26)
    line(1216,689,1690,689,faint)
    label(1215,729,'手指依次沿 .01、.02、.03、.tip',21,soft)
    for i,digit in enumerate(('thumb','index','middle','ring','pinky')):
        chain=[digit+'.'+s+'.L' for s in ('01','02','03','tip')]
        assert all(index[chain[i]]['parent']==chain[i-1] for i in range(1,4))
        y=787+52*i
        label(1218,y,index[chain[0]]['parent'],20,soft,False,'l',True)
        line(1300,y,1327,y,muted,2)
        label(1342,y,digit,22,teal,True,'l',True)
        for j,k in enumerate(chain):
            x=1461+j*67
            if j:line(x-64,y,x,y,muted,1.6)
            dot(x,y,7,col(k))
            if i==0:label(x,y-27,k.split('.')[1],15,soft,False,'m',True)
    label(1216,1065,'接 palm.L',20,soft);label(1354,1065,'staff.L',22,col('staff.L'),True,'l',True)
    line(1216,1103,1690,1103,faint)
    label(1216,1153,'接 head',20,soft);label(1354,1153,'hair.L',22,col('hair.L'),True,'l',True)
    line(1427,1153,1471,1153,muted,2);label(1482,1153,'hair_tip.L',22,col('hair_tip.L'),True,'l',True)
    label(1746,338,'接 pelvis',21,soft)
    legs=['thigh.L','shin.L','foot.L','heel_contact.L','ball.L','ball_contact.L','toes.L']+['toe%d.L'%i for i in range(1,6)]
    tree(1750,386,legs,60,19)
    covered=set(axial+arm+legs+['staff.L','hair.L','hair_tip.L'])|{v['name'] for v in bones if v['name'].endswith('.L') and v['name'].startswith(('thumb','index','middle','ring','pinky'))}
    assert covered=={v['name'] for v in bones if not v['name'].endswith('.R')}
    assert all(index[k]['parent']==v for k,v in {'clavicle.L':'upper_chest','hair.L':'head','staff.L':'palm.L','thigh.L':'pelvis'}.items())
    line(903,1213,2029,1213,faint)
    label(904,1260,'世界与接地',22,col('root'),True)
    label(1061,1260,'world、root 负责整体位移。pelvis 以上通过 FK 旋转试弯。',22,ink)
    label(904,1323,'辅助与参考',22,ochre,True)
    label(1061,1323,'twist 与前臂同轴。指尖、分趾与接触点只供定位。',22,ink)
    for x,c,t in [(66,teal,'左'),(142,red,'右'),(220,ink,'中轴'),(336,ochre,'辅助'),(447,col('hair.L'),'双鬓'),(573,col('root'),'控制'),(685,col('head_mount'),'参考')]:
        dot(x,1441,7,c);label(x+18,1441,t,20,soft)
    label(2070,1441,'数据来源    team/02/bones.json    ·    左图按世界坐标投影，右图按真实父级排列',20,soft,False,'r')
    save('rig')

if __name__=='__main__':rig()
