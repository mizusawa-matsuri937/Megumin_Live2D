"""Scope-calibrated technical sections of left G02, hand and inner rod."""
from layout import *
data=np.load(HERE/'rod_section.npz')
report=json.loads((HERE/'rod_L.json').read_text())
label(77,57,'E03    /    06      ·      手部与露指手套',26,green,True)
label(74,113,'握杆余量',57,ink,True)
label(76,195,'左手使用原始 rod 形态。三处剖面垂直于杆轴，穿过相应手指最接近杆面的三角形中心。',29,pale)
for x,col,t in [(1135,coral,'H02-S 皮肤'),(1376,teal,'G02 手套'),(1610,'#a18955','验证杆')]:
    line(x,143,x+46,143,col,6);label(x+61,129,t,26,ink,True)
rad=float(report['rod']['radius'])
for j,tag in enumerate(['pinky','middle','thumb']):
    x=73+j*601; y=261;w=572
    box(x,y,x+w,860,white,18)
    label(x+30,y+30,['小指侧','中指侧','拇指侧'][j],30,ink,True)
    label(x+232,y+33,'轴向位置   %+.5f BU'%float(data[tag+'_origin']),21,pale)
    panel=Image.new('RGB',(S*526,S*484),'#fcfaf6');pd=ImageDraw.Draw(panel)
    scale=14000.
    def q(u,v):return point(263+u*scale,242-v*scale)
    for k in np.arange(-.02,.021,.005):
        pd.line((*q(k,-.03),*q(k,.03)),fill='#ede8e2',width=S)
        pd.line((*q(-.03,k),*q(.03,k)),fill='#ede8e2',width=S)
    pd.ellipse((*q(-rad,rad),*q(rad,-rad)),fill='#ece5d6',outline='#a18955',width=3*S)
    pd.line((*q(-.0007,0),*q(.0007,0)),fill='#a18955',width=2*S)
    pd.line((*q(0,-.0007),*q(0,.0007)),fill='#a18955',width=2*S)
    for part,col in [('glove',teal),('hand',coral)]:
        for a,b in data[tag+'_'+part]:
            pd.line((*q(*a),*q(*b)),fill=col,width=3*S)
    im.paste(panel,point(x+23,y+89))
left=117
for i,tag in enumerate(['pinky','ring','middle','index','thumb','palm']):
    x=301+i*266
    label(x,905,['小指','无名指','中指','食指','拇指','掌区'][i],25,pale)
    for k,part in enumerate(('hand','glove')):
        val=report[part]['rod']['regions'][tag]['gap_BU']
        if i==0:label(left,952+k*55,['手部','手套'][k],27,(coral,teal)[k],True)
        label(x,952+k*55,f'{val:.8f}',28,(coral,teal)[k],True)
label(77,1098,'区域最小径向间隙以 BU 计。按原始点位分区，取各区域全部三角面到无限长圆柱的最小值。',25,ink)
label(77,1151,'验证杆半径 0.00737028 BU。局部网格有正间隙，尚未验证抓力、摩擦与滑移。图中未放大手与杆之间的空隙。',25,pale)
im.resize((W,H),Image.Resampling.LANCZOS).save(HERE/'rod_section.png')
