"""Quantitative section plots of C01. Only computed triangle-plane intersections are drawn."""
import json, subprocess
from collections import Counter
from sections import Geometry, ray, np, D

paper=0xf4f7fa; card=0xffffff; tint=0xd1e5e9; outline=0x26626d; muted=0x586b7e
ink=0x183249; red=0xa13148; blue=0x275a95; gold=0x95591a; gray=0xc4d0da
class Plot:
    def __init__(self,name,w,h,title,sub):
        self.ops=[]
        self.data=dict(name=name,w=w,h=h,ops=self.ops)
        self.box(0,0,w,h,paper)
        self.box(56,54,9,55,red)
        self.label(91,81,title,48,ink,True)
        self.label(w-56,82,sub,29,muted,False,1)
    def op(self,task,color,*a,**kwargs):
        self.ops.append(dict(task=task,color=color,values=a,**kwargs))
    def box(self,x,y,w,h,c=card):self.op('box',c,x,y,w,h)
    def line(self,x,y,x1,y1,c=gray,t=2,d=0):
        self.op('line',c,x,y,x1,y1,t,*([d] if d else []))
    def label(self,x,y,s,sz=29,c=ink,bold=False,align=0,limit=1900):
        self.op('type',c,x,y,sz,int(bold),align,limit,text=s)
    def dot(self,x,y,c=red,r=6):
        self.op("circle",card,x-r-2,y-r-2,2*r+4,2*r+4)
        self.op("circle",c,x-r,y-r,2*r,2*r)
    def paths(self,loops,xy,box,stroke=3):
        self.op("clip",ink,*box)
        self.op("cut",tint,stroke,outline,paths=[np.column_stack(xy(*p.T)).round(4).tolist() for p in loops])
        self.op("endclip",ink)
    def scale(self,x,y,n,f):
        self.line(x,y,x+n*f,y,muted,3)
        for k in [x,x+n*f]:self.line(k,y-6,k,y+6,muted,2)
        self.label(x+n*f+14,y,('%.5f'%n).rstrip('0')+' BU',21,muted)

def line_sweep(loops,zmin,zmax,step=.00025):
    zs=np.arange(zmin+.00007,zmax,step)
    n=[len(ray(loops,z)) for z in zs]
    return dict(z_window=[zmin,zmax],first=float(zs[0]),step=step,samples=len(zs),hit_hist=dict(Counter(n)),
                last_z_with_over_2_hits=next((round(float(z),7) for z,m in zip(zs[::-1],n[::-1]) if m>2),None))

def cuff(geom,record):
    P=Plot("sleeves",2100,1460,"C01   手腕与宽袖的连接","斜切沿两腕向上追踪    /    局部投影到 X–Z 平面")
    P.label(56,158,"纵剖面朝右为角色前方。浅青表示按截面内外填充的区域，白色为空隙。红线与蓝线沿前后方向取样。",30)
    for sign,name in [(-1,"角色右腕"),(1,"角色左腕")]:
        left=56+(sign+1)*503
        mid=left+490
        P.box(left,216,982,1096)
        P.label(left+37,276,name,41,ink,True)
        q=geom.plane((0.,sign,.42),0.,(1.,0.,0.),(0.,0.,1.),origin=(0,sign*.196,.605))
        loops=[p+[0.,.605] for p in q]
        traces=[q[:,::-1] for q in loops]
        report=dict(Y_sign=sign,trajectory='Y = sign * [0.196 - 0.42 * (Z - 0.605)]',
                    sweep=line_sweep(traces,.590,.674,.0001),cuts={})
        record[name]=report
        f=6230
        xy=lambda x,z:(mid+12+f*(x-.042),345+f*(.663-z))
        P.paths(loops,xy,[left+19,345,941,605])
        P.label(left+939,277,"Z 增大 ↑     前 +X →",27,muted,False,1)
        for z,clr in [(.634,blue),(.606,red)]:
            hits=ray(traces,z)
            a,b=xy(-.025,z);c,_=xy(.115,z)
            y=sign*(.196-.42*(z-.605))
            assert np.allclose(hits,ray(geom.horizontal(z),y),atol=1e-10,rtol=0)
            P.line(a,b,c,b,clr,2.5,6)
            P.label(a-9,b,"%.3f"%z,24,clr,True,1)
            for x in hits:P.dot(*xy(x,z),clr)
            summary=dict(z=z,y=round(y,7),x_front_to_back=hits.round(8).tolist())
            report["cuts"][str(z)]=summary
            if len(hits)==6:
                gaps=[hits[1]-hits[2],hits[3]-hits[4]]
                summary["front_rear_gaps"]=np.round(gaps,8).tolist()
        P.label(mid,405,"上方仅测到外轮廓",28,outline,True,.5)
        P.scale(left+52,988,.02,f)
        P.label(left+39,1069,"Z 0.634",29,blue,True)
        P.label(left+200,1069,"2 次命中，射线穿过一个连续区段。",30)
        P.label(left+39,1138,"Z 0.606",29,red,True)
        P.label(left+200,1138,"6 次命中，对应前袖壁、腕部、后袖壁。",30)
        P.label(left+39,1241,"沿 X 的空隙",30,muted,True)
        P.label(left+255,1241,"前 %.4f BU     后 %.4f BU"%tuple(gaps),34,ink,True)
    P.label(56,1369,"两侧袖口都有真实空隙。沿取样路径往上，右侧在 Z≈0.630、左侧在 Z≈0.628 之后仅剩外轮廓。",29,ink,True)
    P.label(56,1420,"测量来自 C01 兼容 GLB。轨迹按腕部截面中心估计，数字为局部前后净距，不能代替整圈最窄间隙或动态测试。",26,muted)
    return P.data

def layers(geom,record):
    P=Plot("layers",2100,2026,"C01   服装内外层截面","横切六处    /    同一坐标系，各格独立缩放")
    P.label(56,157,"俯视，角色右侧在图左，前方朝下。深色线是三角面与切平面的交线，白色为空隙。圆点为射线命中。",30)
    cells=[
        ("胸前圆扣",.844,.15,.037,[(0.,red)],"中心只穿过前后两面，未见独立扣背。"),
        ("领带与垂带",.768,.102,.041,[(0.,red),(.025,blue)],"红线 2 次。蓝线 4 次，垂带与胸面有约 0.0129 BU 间隙。"),
        ("腰带与扣件",.688,.096,.035,[(0.,red)],"中心只有一个连续区段，扣背和腰间缺少独立界面。"),
        ("裙摆与外套",.544,.136,.028,[(0.,red)],"中线可见前片、内折与后摆。前片斜侧遮挡另见详图。"),
        ("右腿缠带与左腿长袜",.412,.168,.017,[(-.064,red),(.064,blue)],"每条射线先过腿部，再过后摆。腿部未见内外双层。"),
        ("靴筒",.154,.108,.021,[(-.064,red),(.064,blue)],"两侧靴筒各只穿过两面，未见沿筒延续的小腿表面。")]
    for i,(title,z,yspan,x0,probes,note) in enumerate(cells):
        dx=56+(i%2)*1006;dy=211+(i//2)*568;mid=dx+491
        P.box(dx,dy,982,546)
        P.label(dx+34,dy+51,title,35,ink,True)
        P.label(dx+948,dy+51,"Z %.3f"%z,30,muted,True,1)
        allq=geom.horizontal(z)
        q=[p for p in allq if p[:,0].min()<=yspan and p[:,0].max()>=-yspan]
        if i==1:q=[p for p in q if np.min(np.abs(p[:,0]))<.09]
        xspan=.006+max(abs(qi[:,1]-x0).max() for qi in q)
        f=min(455/yspan,174/xspan)
        xy=lambda y,x:(mid+f*y,dy+262+f*(x-x0))
        P.paths(q,xy,[dx+25,dy+78,932,374],2.8)
        cuts=[]
        for yc,clr in probes:
            a,b=xy(yc,x0)
            P.line(a,dy+92,a,dy+433,clr,2.5,6)
            xs=ray(allq,yc)
            cuts.append(dict(y=yc,x_front_to_back=xs.round(8).tolist()))
            for x in xs:P.dot(*xy(yc,x),clr,5)
        record[title]=dict(z=z,cuts=cuts)
        P.scale(dx+35,dy+455,.02,f)
        P.label(dx+34,dy+503,note,27,ink,False,0,917)
    P.label(56,1947,"垂带末端和后摆留有局部间隙。它们在其他位置与四肢、衣物连成同一个主壳。",29,ink,True)
    P.label(56,1996,"仅显示目标局部。虚线从画面下方向上，分别记录各个方向的表面命中。Z 以鞋底为零，单位 BU。",26,muted)
    return P.data

def hem(geom):
    P=Plot("hem",1800,1202,"C01   前片搭接与视线遮挡","右前 45°   /   860 × 1520 原图第 675 行")
    P.label(56,158,"按原始正交相机追踪三条线。下方为相机一侧，从下向上遇到的首个圆点就是对应像素可见的表面。",28)
    row=json.loads((D/'hem.json').read_text())['rows']['675']
    scale=1.075/1520
    z=.492+(760-675.5)*scale
    q=[p@np.array([[1.,-1.],[1.,1.]])/np.sqrt(2) for p in geom.horizontal(z)]
    start=(512.5-430)*scale
    f=14200
    xy=lambda u,d:(583+f*(u-start),233+f*(d-.021))
    P.box(56,214,1058,813)
    P.box(1136,214,608,813)
    P.paths(q,xy,[84,234,1002,741],3)
    P.scale(104,998,.01,f)
    P.label(1060,998,"相机在下方  ↑",25,muted,False,1)
    samples=row['probes']
    for i,(x,label,clr) in enumerate([(500,"A",blue),(512,"B",red),(522,"C",blue)]):
        sample=samples[str(x)][0]
        u=(x+.5-430)*scale
        d=sample['depth']
        assert abs(ray(q,u)[0]-d)<1e-6
        a,b=xy(u,d)
        P.line(a,903,a,b,clr,3,7)
        P.dot(a,b,clr,7)
        P.label(a,935,label,29,clr,True,.5)
        ypos=277+i*192
        P.label(1174,ypos,label+"   第 %d 列"%x,33,clr,True)
        P.box(1174,ypos+43,79,79,int.from_bytes(bytes(sample['rgb']),'big'))
        P.label(1280,ypos+60,"D = %.5f BU"%d,29,ink,True)
        P.label(1280,ypos+107,"底色 RGB %d / %d / %d"%tuple(sample['rgb']),25,muted)
    P.line(1174,809,1702,809)
    P.label(1174,862,"B 命中更靠后的肤色表面",32,red,True)
    P.label(1174,923,"比两侧棕边平均后退约 0.029 BU。",28,ink)
    P.label(1174,976,"此行第 505–517 列均深入前片间。",27,ink)
    P.label(56,1080,"该角度可以从两片之间看见内侧，建议增加内折搭接并复查左右斜侧遮挡。",31,ink,True)
    P.label(56,1141,"切平面 Z = %.6f BU，D = (X − Y) / √2。行列从 0 起计。色块直接读取命中三角面的 4K 底色纹素。"%z,25,muted)
    return P.data

if __name__=='__main__':
    g=Geometry();r=dict(cuffs={},layers={},side_sweeps={})
    charts=[cuff(g,r["cuffs"]),layers(g,r["layers"]),hem(g)]
    for y,ranges in [(0,[(.873,.895),(.833,.855),(.765,.800),(.675,.700),(.53,.565)]),
                     (.025,[(.760,.795)]),(-.212,[(.552,.580)]),(.212,[(.552,.580)]),(-.064,[(.305,.450),(.28,.304),(.125,.213)]),(.064,[(.305,.450),(.28,.304),(.125,.213)])]:
        q=[w[:,::-1] for w in g.side(y)]
        r["side_sweeps"][str(y)]=[line_sweep(q,low,high) for low,high in ranges]
    hands=g.horizontal(.563)
    r['glove_section']={'z':.563}
    for s in [-1,1]:
        hand=[p for p in hands if np.all(s*p[:,0]>.17)]
        assert len(hand)==1
        r['glove_section'][str(s)]={'loop_count':len(hand),'y':s*.212,'x_front_to_back':ray(hand,s*.212).round(8).tolist()}
    r["tiny_shell_probe"]=dict(z=.822785,y=.05372,x_front_to_back=ray(g.horizontal(.822785),.05372).round(9).tolist())
    (D/'sections.json').write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n')
    subprocess.run(["swift",str(D/"plot.swift")],input=json.dumps(charts).encode(),check=True)

