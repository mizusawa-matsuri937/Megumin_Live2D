"""Proportion plate from N01 markers and section records."""
from plates import *
start("惠惠 · N01 位置与比例基准","世界坐标正面与角色右侧投影，配静态肢体骨长和截面测量表。E03 技术辅助图。")
rect(0,0,W,T,bg)
rect(48,43,9,68,red,4)
label(79,74,'惠惠   /   静止比例与关节中心',45,ink,True)
label(2070,64,'E03     •     01    /    N01    A-POSE',26,red,True,'r',True)
label(2070,104,'工程辅助图    ·    正交投影    ·    世界单位 BU',21,soft,False,'r')
rect(48,148,1182,1240,paper,24)
rect(1252,148,820,680,paper,24)
rect(1252,850,820,538,paper,24)
front,side=429,886
scale=925.
Y=lambda z:1330-z*scale
label(front,202,'正面   /   从 +X 观察',26,ink,True,'m')
label(side+45,202,'右侧   /   从 -Y 观察',26,ink,True,'m')
for i in range(6):
    y=Y(q['crown'][2]-i*H)
    line(153,y,1012,y,faint)
    line(141,y,154,y,soft)
    label(128,y,f'{i} H',22,red if i in [0,1] else soft,True,'r',True)
line(148,Y(q['crown'][2]),148,Y(0),muted,1)
for z,color in ((q['ground'][2],teal),(0,soft)):
    line(146,Y(z),1180,Y(z),color,2)
label(124,Y(.009),'地面',20,soft,False,'r')
label(188,1356,'鞋底  0.000',20,soft)
label(672,1356,'赤足  0.018',20,teal)
def xy(k,profile):
    p=q[k]
    return ((side+scale*p[0]) if profile else (front+scale*p[1]),Y(p[2]))
def point(k,profile):
    return xy(k,profile)
for profile in [False,True]:
    for name,v in sections.items():
        if profile and name.endswith('.L'):continue
        i=0 if profile else 1
        x0=side if profile else front
        y=Y(v['z'])
        x1=x0+v['min'][i]*scale;x2=x0+v['max'][i]*scale
        line(x1,y,x2,y,bar,4)
        for x in (x1,x2):line(x,y-5,x,y+5,bar,2)
    def chain(names,col,w,r):
        p=[xy(k,profile) for k in names]
        for a,c in zip(p,p[1:]):line(*a,*c,col,w)
        for x,y in p:
            dot(x,y,r,col)
            if r>5:dot(x,y,r-3.2,paper)
    chain(['crown','head','chin'],muted,2,6)
    chain(['head','upper_neck','neck','thorax','chest','waist','spine','pelvis'],ink,5,8)
    for s in ('R' if profile else 'RL'):
        suffix='.'+s
        cc=red if s=='R' else teal
        a=lambda names:[name+suffix for name in names.split()]
        chain(['thorax']+a('clavicle shoulder elbow wrist palm'),cc,5,8)
        chain(['pelvis']+a('hip knee ankle toe'),cc,5,8)
        for finger in ('thumb','index','middle','ring','little'):
            codes=['cmc','mcp','ip','tip'] if finger=='thumb' else ['mcp','pip','dip','tip']
            chain([('wrist' if finger=='thumb' else 'palm')+suffix]+[finger+'.'+k+suffix for k in codes],cc,1.8,2.1)
        for n in range(1,6):
            k='toe'+str(n)
            chain(a('toe '+k+' '+k+'.tip'),cc,1.8,2.1)
        chain(a('heel ankle ball'),muted,1.8,3.5)
        for k in a('twist_1 twist_2 seam scapula'):dot(*xy(k,profile),4.5,ochre)
for k,t in [('crown','发顶'),('chin','下颏'),('shoulder.R','肩'),('elbow.R','肘'),
            ('hip.R','髋'),('knee.R','膝'),('ankle.R','踝')]:
    x,y=xy(k,True)
    line(x+13,y,1013,y,muted,1.25)
    label(1031,y,t,20,soft)
    label(1185,y,f'{q[k][2]:.4f}',22,ink,True,'r',True)
label(634,307,'H',24,red,True,'m',True)
label(634,352,f'{H:.3f}',38,ink,True,'m',True)
label(634,394,'发顶至下颏',20,soft,False,'m')
for y in (Y(q['crown'][2]),Y(q['chin'][2])):
    line(722,y,740,y,red)
line(731,Y(q['crown'][2]),731,Y(q['chin'][2]),red)
for k,title,x,c in [('wrist.R','右腕',196,red),('wrist.L','左腕',649,teal)]:
    y=xy(k,False)[1]
    label(x,y-26,title,19,c,True,'m')
for y,l,r in [(957,'穿鞋',b['stature']['shoe_heads']),(1046,'赤足',b['stature']['bare_heads'])]:
    label(675,y,l+'头身',20,soft,False,'m')
    label(675,y+39,f'{r:.4f}',34,ink,True,'m',True)
# Bilateral values and inherited section widths
label(1296,204,'双侧骨段',32,ink,True)
label(2026,206,'三维中心距   /   BU',21,soft,False,'r')
cols=(1612,1810,2026)
label(1295,273,'区段',21,soft)
for x,title,c in zip(cols,['角色左侧','角色右侧','左减右'],[teal,red,soft]):
    label(x,273,title,21,c,True,'r')
for i,(name,key) in enumerate([('上臂','upper_arm'),('前臂','forearm'),('肩至腕','shoulder_to_wrist_chain'),
                                ('大腿','thigh'),('小腿','shin'),('髋至踝','hip_to_ankle_chain')]):
    y=335+61*i
    if i in (2,5):rect(1279,y-26,768,52,'#f5f3ee',8)
    else:line(1295,y-31,2026,y-31,faint)
    label(1296,y,name,23,ink,i in (2,5))
    for x,kk in zip(cols,('L','R','L_minus_R')):
        v=segs[kk][key]
        s=f'{v:.6f}' if kk!='L_minus_R' or not v else f'{v:+.6f}'
        label(x,y,s,25,ochre if kk=='L_minus_R' and v else ink,i in (2,5),'r',True)
label(1296,707,'底色行是两段骨长之和。弯曲时，两端直线距离会缩短。',21,soft)
label(1296,756,'中性位转角',21,ink,True)
label(1458,756,'肘  %.2f° / %.2f°     膝  %.2f° / %.2f°'%tuple(b['pose'][s][k+'_rest_turn_deg'] for k in ['elbow','knee'] for s in 'LR'),21,soft)
label(1296,908,'肩宽与截面',32,ink,True)
label(2026,910,'横向跨度   /   BU',21,soft,False,'r')
widths=[('两肩关节中心',b['widths_BU']['shoulder']['Y'],q['shoulder.L'][2]),
        ('肩部表面',sections['shoulder']['width'],sections['shoulder']['z']),
        ('腰部表面',sections['waist']['width'],sections['waist']['z']),
        ('两髋关节中心',b['widths_BU']['hip']['Y'],q['hip.L'][2])]
for i,(name,w,z) in enumerate(widths):
    y=980+67*i
    label(1296,y,name,22,ink)
    label(1579,y,f'Z {z:.3f}',21,soft,False,'r',True)
    rect(1610,y-5,231,10,faint,5)
    rect(1610,y-5,int(w*1140),10,bar if '表面' in name else ink,5)
    label(2026,y,f'{w:.6f}',25,ink,True,'r',True)
line(1296,1225,2028,1225,faint)
label(1296,1271,'E01 K 与 N01 的 8 处同位置截面宽度、深度均一致。',22,ink,True)
label(1296,1322,'覆盖肩、腰，以及双侧大腿、膝和小腿。',21,soft)
for x,col,s in [(68,teal,'左侧'),(184,red,'右侧'),(298,ink,'中轴'),(411,ochre,'导向与接续点'),(636,bar,'体表截面')]:
    dot(x,1441,7,col);label(x+18,1441,s,20,soft)
label(2070,1441,'数据来源    E02 N01  /  joints.json   ·   bilateral.json    +    E01 K  /  proportions.json',20,soft,False,'r')
save('proportions')
