"""Construct plots directly from section coordinates. The drawing process receives numbers only."""
import json, subprocess, tempfile
import numpy as np
ink="183344"
muted="496478"
pale="D1DDE5"
red="922D4E"
teal="116F6E"
sleeve="D5DFEA"
hand="BDE4DF"
alert="E9A59F"
lightred="F6D2CB"
white="FFFFFF"
hands=["角色右手","角色左手"]
class Page:
    def __init__(self,n,title,sub,h=1230):
        self.c=[]
        self.obj=dict(name=n,width=1740,height=h,commands=self.c)
        self.box(40,33,7,48,red)
        self.text(66,57,title,43,ink,face="Semibold")
        self.text(1696,57,"C01   /   C2-1     ·     原始网格截面",24,muted,"right")
        self.text(42,117,sub,25,muted)
        self.line([[42,155],[1698,155]],pale,2)
    def cmd(self,kind,xy,color,size=0,**kw):
        self.c.append(dict(kind=kind,xy=np.asarray(xy).round(3).tolist(),color=color,size=size,**kw))
    def text(self,x,y,label,size,c=ink,align="left",face="Medium"):
        self.cmd("text",[[x,y]],c,size,label=label,align=align,face=face)
    def line(self,pts,c,width=2):
        self.cmd("line",pts,c,width)
    def box(self,x,y,w,h,c):
        self.cmd("box",[[x,y],[w,h]],c)
    def shape(self,pts,bg,stroke,stroke_width=2):
        self.cmd("fill",pts,bg)
        self.line(pts,stroke,stroke_width)
    def scale(self,x,y,s,length=10):
        self.line([[x,y-6],[x,y+6],[x,y],[x+s*length,y],[x+s*length,y-6],[x+s*length,y+6]],muted,2)
        self.text(x+s*length+12,y,f"{length/1000:.3f} BU",20,muted)

def project(x,y,k,u,v):
    def tr(pts):
        return (np.asarray(pts)-[u,v])*[k,-k]+[x,y]
    return tr

def web_chart(d):
    page=Page("webs","中指和无名指在何处相连","沿中指尖向腕部取平行截面，左右采用镜像坐标。上方为手背，左侧朝食指，右侧朝小指。")
    k=14.
    for i,(r,c) in enumerate(d):
        x=40+840*i
        page.text(x+5,202,hands[i],32,ink,face="Semibold")
        page.text(x+808,201,f"首次连通   {r['web_contact']['middle-ring']['s']/1000:.6f} BU",24,teal,"right")
        for j,s in enumerate((34,38)):
            h=233+j*428
            page.box(x,h,820,408,white)
            page.text(x+27,h+46,f"距中指尖   {s/1000:.3f} BU",25,muted)
            loops=c['transverse'][s]['q']
            gaps=c['transverse'][s]['gaps']
            label="两指轮廓已连成一圈" if len(loops)==3 else f"间隙   {gaps[1][0]/1e3:.6f} BU"
            page.text(x+790,h+46,label,25,red if i==0 else teal,"right")
            t=project(x+410,h+225,k,5.5,8)
            for q in loops:
                broad=np.ptp(q[:,0])>16
                page.shape(t(q),lightred if broad else hand,red if broad else teal,2.6)
            for sx,name in zip((-11.9,0,11.1,22.4),('食','中','无名','小')):
                page.text(t([sx,0])[0],h+357,name,23,muted,'center')
            if len(loops)==4:
                dist,ga,gb=gaps[1]
                page.line(t([ga,gb]),red,4)
                mid=t((ga+gb)/2)
                page.line([mid-[0,10],mid-[0,116],mid-[4,121]],red,2)
                page.line([mid-[0,116],mid+[5,-121]],red,2)
    page.scale(44,1138,k)
    page.text(1696,1138,"深红横线标出同一截面上两条闭合折线的最近间距。三维活动余量仍需另测。",24,muted,"right")
    page.text(44,1190,"两手的四根长指均有独立远端。右手先连通，建议重点恢复指根凹口，并让露指手套另有收边。",24,ink)
    return page.obj

def cuff_chart(d):
    page=Page("cuffs","袖腔逐渐收窄，深处与手腕相连","沿中指尖向腕部取四个截面。灰蓝为袖壁，青绿为腕部，白色为间隙。右侧两列仅按闭合轮廓绘制，不再区分腕与袖。",h=1340)
    k=2.86
    for j,s in enumerate((110,130,132,139)):
        page.text(240+j*420,198,f"{s/1000:.3f} BU",26,ink,"center",face="Semibold")
    for i,(r,c) in enumerate(d):
        y=230+485*i
        for j,s in enumerate((110,130,132,139)):
            x=40+j*420
            page.box(x,y,400,464,white)
            q=c['wrist'][s]['q']
            if j==0:
                page.text(x+21,y+31,hands[i],24,ink,face="Semibold")
            t=project(x+200,y+228,k,3,-2)
            for j0,v in enumerate(q):
                fill=(sleeve if s<132 else 'E3E8EE') if j0==0 else white if j0==1 else hand
                page.shape(t(v),fill,muted if j0<2 else teal,2.2)
            if s<=130:
                g,a,b=c['wrist'][s]['g']
                page.line(t([a,b]),red,3)
                page.text(x+200,y+427,f"间隙   {g/1e3:.6f} BU",23,red,"center")
            elif s==132:
                page.text(x+200,y+427,"内腔局部仍有空隙",22,muted,"center")
            else:
                page.text(x+200,y+427,"仅见一个外轮廓",22,muted,"center")
    page.scale(44,1227,k,50)
    page.text(1696,1227,"标尺适用于全部八个截面，红线为截面内最短间隙。",23,muted,"right")
    bridge=[q[0]['cuff_bridge']['s']/1000 for q in d]
    page.text(44,1288,f"沿网格从腕部追到袖内壁，路径最深处为右手 {bridge[0]:.6f} BU、左手 {bridge[1]:.6f} BU。当前空腔无法贯通整条前臂。",25,ink)
    return page.obj

def tip_chart(d):
    page=Page("tips","细长的指尖来自实际几何","四指分别纵切。指尖向左，手背向上。两条竖线距各指最远点 0.002 与 0.008 BU，图下列出对应横截面的厚度。",h=1220)
    k=22.2
    for j,name in enumerate(['食指','中指','无名指','小指']):
        page.text(240+j*420,195,name,27,ink,"center",face="Semibold")
    for i,(r,c) in enumerate(d):
        y=229+430*i
        for j,name in enumerate(['index','middle','ring','little']):
            x=40+j*420
            page.box(x,y,400,410,white)
            if j==0:
                page.text(x+21,y+32,hands[i],24,ink,face="Semibold")
            t=project(x+42,y+265,k,0,0)
            for arr in c['digits'][name]['runs']:
                page.shape(t(arr),hand,teal,2.8)
            for s,bg in [(2,red),(8,muted)]:
                page.line(t([[s,-4.25],[s,9.2]]),bg,2.2)
            f=r['fingers'][name]
            page.text(x+186,y+380,f"{f['wh_2'][1]/1000:.6f}",23,red,"right")
            page.text(x+199,y+380,"/",21,pale,"center")
            page.text(x+213,y+380,f"{f['wh_8'][1]/1000:.6f} BU",23,muted)
    page.scale(44,1124,k,5)
    page.text(1696,1124,"纵切面经过距各指尖 0.002 BU 的横截面宽度中点。右边为取样截止处。",22,muted,"right")
    page.text(44,1177,"末端明显收成薄片。测量对应截面总厚度，指甲与指腹的实际分界仍需白模和材质近景共同判断。",24,ink)
    return page.obj

def draw(analyses,here):
    pages=[web_chart(analyses),tip_chart(analyses),cuff_chart(analyses)]
    with tempfile.TemporaryDirectory(dir=here,prefix='chart-cache-') as cache:
        subprocess.run(['swift','-module-cache-path',cache,str(here/'charts.swift')],input=json.dumps(pages).encode(),check=True)

