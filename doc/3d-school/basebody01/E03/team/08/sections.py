"""Engineering sections for E03, cut from the posed source triangle surfaces."""
from trials import D,read,warp,motion,json,np
import legs_v2 as legs
from xml.etree.ElementTree import fromstring
from html import escape

INK='#302a39'
MUTED='#685f71'
RUBY='#9c405b'
SKIN='#a75d4a'
GARMENT='#40396d'
BONE='#397d75'
HOT='#b5453a'

def text(x,y,t,size=24,col=INK,weight='500',align='start'):
    return f'<text x="{x}" y="{y}" font-size="{size}" fill="{col}" font-weight="{weight}" text-anchor="{align}">{escape(t)}</text>'

def segments(q,f,height):
    a=q[f];b=a[:,[1,2,0]]
    cond=(a[:,:,1]<height)!=(b[:,:,1]<height)
    assert np.isin(cond.sum(1),[0,2]).all()
    A=a[cond];B=b[cond]
    s=A+(B-A)*((height-A[:,1])/(B[:,1]-A[:,1]))[:,None]
    return s[:,[0,2]].reshape(-1,2,2)

def panel(x,idx,title,y0,center,scale,curves,bones,metrics):
    top=253;w=722;h=516
    cx,cz=center
    def xy(a,b):
        return x+w/2+(a-cx)*scale,top+h/2-(b-cz)*scale
    lines=[text(x,216,title,29,INK,'650'),text(x+w,215,f'Y = +{y0:.3f} BU',20,MUTED,'500','end'),
           f'<rect x="{x}" y="{top}" width="{w}" height="{h}" rx="16" stroke="#dedadd" fill="#ffffff"/>',
           f'<defs><clipPath id="panel{idx}"><rect x="{x}" y="{top}" width="{w}" height="{h}" rx="16"/></clipPath></defs>',
           f'<g clip-path="url(#panel{idx})">']
    for tick in np.arange(-.4,.85,.020):
        X,Y=xy(tick,tick)
        if x<X<x+w:lines.append(f'<line x1="{X:.2f}" y1="{top}" x2="{X:.2f}" y2="{top+h}" stroke="#efecef"/>')
        if top<Y<top+h:lines.append(f'<line x1="{x}" y1="{Y:.2f}" x2="{x+w}" y2="{Y:.2f}" stroke="#efecef"/>')
    for points,color,thick in curves:
        q=points.copy()
        q[:,:,0],q[:,:,1]=xy(points[:,:,0],points[:,:,1])
        lo,hi=q.min(1),q.max(1)
        q=q[(lo[:,0]<x+w)&(hi[:,0]>x)&(lo[:,1]<top+h)&(hi[:,1]>top)]
        path=''.join(f'M{u:.2f} {v:.2f}L{a:.2f} {b:.2f}'for (u,v),(a,b) in q)
        assert len(q)>50
        lines.append(f'<path d="{path}" fill="none" stroke="{color}" stroke-width="{thick}" stroke-linecap="round"/>')
    for a,b in zip(bones,bones[1:]):
        u,v=xy(*a);xx,yy=xy(*b)
        lines.append(f'<line x1="{u:.2f}" y1="{v:.2f}" x2="{xx:.2f}" y2="{yy:.2f}" stroke="{BONE}" stroke-width="2.4" stroke-dasharray="8 7"/>')
    u,v=xy(*bones[1])
    lines.append(f'<circle cx="{u:.2f}" cy="{v:.2f}" r="7" fill="#ffffff" stroke="{BONE}" stroke-width="3"/>')
    l=x+22;r=l+.020*scale;yy=top+h-29
    lines.append(f'<rect x="{l-8}" y="{yy-19}" rx="7" width="{r-l+116}" height="36" fill="#ffffff"/>')
    for a,b,c,d in [(l,yy,r,yy),(l,yy-6,l,yy+6),(r,yy-6,r,yy+6)]:
        lines.append(f'<line x1="{a}" y1="{b}" x2="{c}" y2="{d}" stroke="{MUTED}" stroke-width="2"/>')
    lines += [text(r+11,yy+6,'0.020 BU',17,MUTED),'</g>']
    for j,(label,value,color) in enumerate(metrics):
        x0=x+j*245
        lines += [text(x0,816,label,20,MUTED),text(x0,862,value,32,color,'650')]
    return ''.join(lines)

def write(linear):
    base,f,_,_=read('legs')
    kit,t,_,_=read('shorts_eval')
    def tracks(p,bones):
        return warp(p,legs.bilateral(p),bones,linear)[0]
    sit=motion(90,90,0,90,90)
    bent=motion(0,120)
    vb=tracks(base,sit);vk=tracks(kit,sit);knee=tracks(base,bent)
    info=json.loads((D/'v2_comparison.json').read_text())['D_final_LBS' if linear else 'E_final_DQ']
    h=info['sit'];k=info['knee_L_120'];colour=HOT if linear else BONE
    variant='A · 线性蒙皮' if linear else 'B · 保体积蒙皮'
    s=['<svg xmlns="http://www.w3.org/2000/svg" width="1600" height="1040" viewBox="0 0 1600 1040" font-family="PingFang SC, Hiragino Sans GB, Heiti SC, sans-serif">',
       '<rect x="0" y="0" width="1600" height="1040" fill="#f7f5f2"/>',
       text(54,54,'E03    /    08    ·    髋膝运动研究',22,RUBY,'650'),
       text(1546,54,'N01   /   左侧纵剖     +X 向右 · +Z 向上',20,MUTED,'500','end'),
       text(54,119,variant,43,INK,'650'),
       text(54,158,'同一组权重、关节中心与姿态角。两图均取变形后的三角面与固定平面的交线。',22,MUTED)]
    for i,(color,label) in enumerate([(SKIN,'体表'),(GARMENT,'短裤'),(BONE,'骨轴投影')]):
        x=1100+136*i
        s += [f'<line x1="{x}" y1="113" x2="{x+30}" y2="113" stroke="{color}" stroke-width="4"/>',text(x+43,120,label,20,color,'600')]
    s.append(panel(54,1,'双髋与双膝各屈曲 90°',.049,(.058,.645),2350,
        [(segments(vb,f,.049),SKIN,2.6),(segments(vk,t,.049),GARMENT,2.)],
        [(.033,.688),(.031,.619),(.281,.626)],
        [('髋段体积保留',f"{h['hip']['cap_volume_ratio']:.1%}",colour),('衣身相交对数',str(h['body_short']['contacts']),INK),
         ('最小间隙 · BU',f"{h['body_short']['distance_BU']:.6f}",INK)]))
    sh=np.array(legs.ANKLE['L'])
    rot,tr=bent['shin.L'];tip=rot@sh+tr
    s.append(panel(824,2,'左膝屈曲 120°',.053,(-.012,.397),3700,
        [(segments(knee,f,.053),SKIN,2.6)],[(.031,.619),(.038,.369),tip[[0,2]]],
        [('膝段有向体积比',f"{k['knee_L']['cap_volume_ratio']:.1%}",colour),
         ('自交对数',str(k['body_self']['contacts']),colour),('负向法线点积面数',str(k['knee_L']['flipped_reference_dot']),colour)]))
    s += ['<line x1="54" y1="907" x2="1546" y2="907" stroke="#d9d5da" stroke-width="1.5"/>',
          text(54,953,'体积由静止切片同一圈边界封口估计。相交统计覆盖整个局部网格，自交检查跳过共享顶点的三角形。',21,MUTED),
          text(54,993,'法线与局部旋转后的参考方向比较。出现自交时，有向体积比仅供定位缺陷。',21,MUTED),
          text(1546,993,'技术图    /    数值试弯',20,RUBY,'600','end'),'</svg>']
    content='\n'.join(s)
    fromstring(content)
    (D/('sections_linear.svg'if linear else 'sections.svg')).write_text(content+'\n')

if __name__=='__main__':
    write(False);write(True)
    item=dict(id='legs_AB',title='坐姿与深屈膝纵剖',group='compare',defaultView='pair',
        note='技术图取 N01 实际网格数值试弯。相同权重下，线性蒙皮左膝 120° 出现 155 对非共享三角面自交，保体积方案降至 0。髋部坐姿截段的体积保留从 83.2% 提高到 95.8%。纵剖用于定位折痕，接地和整身观感另见实际渲染。',
        frames=[dict(src='team/08/'+src,angle=90,label='髋膝纵剖',mode='section',step='target',variant=variant,pair='legs_AB_sagittal')
                for src,variant in [('sections.svg','B 保体积蒙皮'),('sections_linear.svg','A 线性蒙皮')]])
    (D/'gallery.json').write_text(json.dumps([item],ensure_ascii=False,indent=1)+'\n')
