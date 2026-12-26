"""Produce engineering diagrams from N01 triangle intersections with one sagittal plane."""
from html import escape
from xml.etree import ElementTree
from fixtures import *
Y=.0667
PALETTE={'Skin':'#af6553','Sock':'#2c8179','Last':'#53436b','Strap':'#ba2357','Tongue':'#ba811e',
         'Cap':'#546682','Heel':'#546682','Trim1':'#546682','Trim2':'#546682'}

def segments(d,offset):
    q=d.q+offset
    a=q[d.f]
    b=a[:,[1,2,0]]
    m=(a[:,:,1]<Y)!=(b[:,:,1]<Y)
    assert np.isin(m.sum(1),(0,2)).all()
    u,v=a[m],b[m]
    pts=u+(v-u)*((Y-u[:,1])/(v[:,1]-u[:,1]))[:,None]
    return pts[:,[0,2]].reshape(-1,2,2)

def tag(t,x,y,size=24,colour='#272637',bold=500,align='start'):
    return f'<text x="{x}" y="{y}" font-size="{size}" fill="{colour}" font-weight="{bold}" text-anchor="{align}">{escape(str(t))}</text>'

def pane(label, curves, left, top, width, height, bounds, highlight=None, floor=False):
    x0,z0,x1,z1=bounds
    scale=min(width/(x1-x0),height/(z1-z0))
    def px(x):return left+width*.5+(x-(x0+x1)*.5)*scale
    def py(z):return top+height*.5-(z-(z0+z1)*.5)*scale
    s=[f'<defs><clipPath id="clip{label}"><rect x="{left}" y="{top}" width="{width}" height="{height}" rx="14"/></clipPath></defs>',
       f'<rect x="{left}" y="{top}" width="{width}" height="{height}" fill="#fff" rx="14" stroke="#dedddd"/>',
       f'<g clip-path="url(#clip{label})">']
    interval=.010 if scale<10000 else .002
    for x in np.arange(-.07,.155,interval):
        y=py(x);xx=px(x)
        if top<y<top+height:
            s.append(f'<path d="M{left} {y:.1f} h{width}" stroke="#f0eff1" fill="none"/>')
        if left<xx<left+width:
            s.append(f'<path d="M{xx:.1f} {top} v{height}" stroke="#f0eff1" fill="none"/>')
    if floor:
        s.append(f'<path d="M{left} {py(0):.1f} h{width}" stroke="#8b8c95" stroke-dasharray="6 5" fill="none" stroke-width="1.5"/>')
    for k,pairs in curves.items():
        q=pairs.copy()
        q[:,:,0]=px(q[:,:,0]);q[:,:,1]=py(q[:,:,1])
        lo,hi=q.min(1),q.max(1)
        q=q[(lo[:,0]<left+width)&(lo[:,1]<top+height)&(hi[:,0]>left)&(hi[:,1]>top)]
        path=''.join(f'M{x1:.2f},{y1:.2f}L{x2:.2f},{y2:.2f}' for (x1,y1),(x2,y2) in q)
        if path:s.append(f'<path fill="none" stroke="{PALETTE[k]}" stroke-linecap="round" stroke-width="{1.65 if scale<10000 else 2.3}" d="{path}"/>')
    if highlight is not None:
        xa,za,xb,zb=highlight
        s.append(f'<rect x="{px(xa)}" y="{py(zb)}" width="{(xb-xa)*scale}" height="{(zb-za)*scale}" fill="none" stroke="#999" stroke-width="1.8" stroke-dasharray="6 4"/>')
    l=left+28;r=l+interval*scale;y=top+height-30
    s.append(f'<path stroke="#625b71" stroke-width="2" fill="none" d="M{l} {y-4}v8m0 -4H{r}m0 -4v8"/>')
    s.append(tag(f'{interval:.3f} BU',r+12,y+5,17,'#625b71'))
    s.append('</g>')
    return ''.join(s)

def diagram(curves,title,sub,stats,bounds,detail,out,ground=False):
    s=['<svg xmlns="http://www.w3.org/2000/svg" width="1600" height="1040" viewBox="0 0 1600 1040" font-family="PingFang SC, Heiti SC, sans-serif">',
       '<rect width="1600" height="1040" fill="#f7f5f2"/>',
       tag('E03    /    09     •     足踝运动研究',52,56,23,'#9c405b',600),
       tag(title,52,118,42,'#2d2739',650),tag(sub,52,163,23,'#625b71'),
       tag('N01  /  左侧    Y = +0.0667 BU',1544,56,21,'#625b71',500,'end')]
    entries=[('Skin','皮肤'),('Sock','短袜'),('Last','鞋身与外底'),('Tongue','鞋舌'),('Strap','搭带'),('Heel','包头与后跟')]
    for i,(k,lab) in enumerate(entries):
        xx=756+i*130
        s.append(f'<circle cx="{xx}" cy="113" r="6" fill="{PALETTE[k]}"/>')
        s.append(tag(lab,xx+12,119,19,'#4b445a'))
    s.append(pane('overview',curves,52,196,797,670,bounds,detail,ground))
    s.append(pane('detail',curves,865,196,682,670,detail,None,ground))
    s.append(tag('整体截面',79,237,20,'#645a70',600))
    s.append(tag('局部放大',895,237,20,'#645a70',600))
    for x,(label,value) in zip([56,448,846,1244],stats):
        s.extend([tag(label,x,913,20,'#716c7c'),tag(value,x,954,30,'#332b42',600)])
    s.append(tag('工程辅助图  /  依据 Blender 导出的 N01 三角面，按局部权重做平面双四元数试弯后与固定平面求交。统计覆盖完整左足与鞋袜，截线只显示所切位置。',56,1009,19,'#756b78'))
    s.append('</svg>')
    doc=''.join(s)
    ElementTree.fromstring(doc)
    (HERE/out).write_text(doc)

def main():
    p=items('L')
    records=json.loads((HERE/'candidate_L.json').read_text())
    candidates=dict(id='foot_AB',title='踝部权重与鞋舌截面',group='compare',defaultView='pair',note='N01 实际三角面纵剖。局部双四元数试弯，踝背屈 18°。观察放大区鞋舌、搭带与鞋面的相交。图中的接触对数覆盖左足全部试件。',frames=[])
    for version in 'BA':
        bind(p,version)
        cell=records[version+'_DQ']['up_100']
        pose(p,cell['angles'])
        curves={k:segments(d,np.zeros(3)) for k,d in p.items()}
        n=sum(d['contacts'] for k,d in cell['contacts'].items() if not k.endswith('-self'))
        m=sum(d['contacts'] for k,d in cell['contacts'].items() if k.endswith('-self'))
        a,_,_,_,b=cell['skin']['edge_ratio_min_p01_median_p99_max']
        stats=[('组件间接触三角面对',f'{n:,}'),('自交候选三角面对',f'{m:,}'),
               ('皮肤边长比范围',f'{a:.3f} – {b:.3f}'),('局部封口体积变化',f"{(cell['skin']['volume_ratio_fixed_cap']-1)*100:+.3f}%")]
        name='joint_'+version+'.svg'
        kind='窄带分区' if version=='A' else '随足背过渡'
        diagram(curves,version+'    '+kind,'踝背屈 18°    /    小腿固定    /    鞋舌、搭带与鞋身',stats,
                (-.027,-.018,.144,.124),(.041,.043,.083,.083),name)
        candidates['frames'].append(dict(src='team/09/'+name,angle=90,label='左足纵剖',mode='section',
                                          step='target',variant=version+' '+kind,pair='foot_AB_sagittal'))
    bind(p,'B')
    heel=dict(id='foot_tip',title='踮脚与鞋底支撑截面',group='feet',note='N01 实际足部和鞋袜三角面纵剖。局部双四元数姿态试算，将鞋底最低点对准地面。数据覆盖整只左足，图中截线只覆盖 Y = +0.0667 BU。',frames=[])
    for step,key,lab in [('target','tip_100','目标'),('mid','tip_50','中间'),('start','start','起始'),('return','return','复位')]:
        cell=records['B_DQ'][key]
        pose(p,cell['angles'])
        delta=np.array(cell['shod']['offset_BU'])
        curves={k:segments(d,delta) for k,d in p.items()}
        sign=cell['angles']
        name='tip_'+step+'.svg'
        stats=[('鞋跟离地高度  /  BU',f"{cell['shod']['heel_clearance_BU']:.6f}"),('前掌离地高度  /  BU',f"{cell['shod']['ball_clearance_BU']:.6f}"),
               ('外底近地点  /  ≤ 0.00001 BU',str(cell['shod']['near_1e5'])),('皮肤与鞋身净距  /  BU',f"{cell['gaps_and_face_ids']['Skin-Last'][0]:.6f}")]
        diagram(curves,'前掌支撑    /    '+lab,
                f'踝 {sign[0]:g}°    /    前掌 {sign[1]:g}°    /    趾根 {sign[2]:g}°    /    鞋底 Z = 0',
                stats,(-.025,-.021,.145,.119),(.049,-.014,.112,.047),name,True)
        heel['frames'].append(dict(src='team/09/'+name,angle=90,label='左足纵剖',mode='section',step=step,
                                    variant='鞋底支撑',pair='foot_tip_sagittal'))
    dump('gallery.json',[candidates,heel])
if __name__=='__main__':main()
