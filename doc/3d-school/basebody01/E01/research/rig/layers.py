"""Clothing opening study from actual E01 garment control patches."""
from figures import *
def chart(mode='K'):
    c=Diagram(1900,1460,'coverage','运动服开口与候选遮挡区',
         '身体 '+mode+'    /    按实际衣片与控制面的对应关系着色    /    仅用于检查，正式画面保留全部身体面')
    m=np.load(here/f'masks_{mode}.npz')
    stats=json.loads((here/'coverage.json').read_text())[mode]
    c.box(1290,189,552,1114,LIGHT,20)
    for u,sign,title in ((359,1,'正面'),(973,-1,'背面')):
        c.txt(u,213,title,27,BLUE,True,'middle')
        c.line([(u,250),(u,1305)],RULE,1.6,True)
        for name,y0,z0 in [('shirt',276,.926),('shorts',855,.736)]:
            f=m[name+'_control_faces'];v=m[name+'_control_vertices']
            ids=m[name+'_cage_face'];guard=m[name+'_guard'][ids]
            def project(vi):
                xyz=v[vi]
                return np.c_[u+sign*xyz[:,1]*1900,y0-1900*(xyz[:,2]-z0)]
            corners=v[f]
            visible=np.cross(corners[:,2]-corners[:,0],corners[:,3]-corners[:,1])[:,0]*sign>0
            for j in np.argsort(corners[:,:,0].mean(1)*sign):
                if not visible[j]: continue
                poly=project(f[j])
                c.polygon(poly,'#f5dfc1' if guard[j] else '#d4eeea')
                c.line(np.vstack([poly,poly[0]]),'#b48054' if guard[j] else '#55998d',1.3)
            for tag,op in stats['pieces'][name]['openings'].items():
                xyz=np.array(op['vertices']); xy=project(xyz)
                front=v[xyz,0]*sign
                for j in range(len(xy)):
                    if front[j]+front[j-1]>=2*front.mean():
                        c.line([xy[j-1],xy[j]],RUBY,4.5)
        c.line([(u-250,787),(u+250,787)],RULE,1.5)
        for xx,yy,text in [(u-104,254,'领口'),(u+205,584,'袖口'),(u,743,'下摆'),(u,816,'裤腰'),(u-98,1311,'裤脚'),(u+98,1311,'裤脚')]:
            c.txt(xx,yy,text,20,BLUE,True,'middle')
    c.txt(1325,246,'开口周长',28,INK,True)
    c.txt(1802,246,'控制网格  ·  BU',20,SOFT,False,'end')
    rows=[('shirt','neck','领口'),('shirt','sleeve.L','左袖口'),('shirt','sleeve.R','右袖口'),
          ('shirt','hem','上衣下摆'),('shorts','belt','裤腰'),('shorts','leg.L','左裤脚'),('shorts','leg.R','右裤脚')]
    for j,(piece,opening,label) in enumerate(rows):
        y=312+j*55; op=stats['pieces'][piece]['openings'][opening]
        c.line([(1325,y-29),(1800,y-29)],RULE,1.4)
        c.txt(1325,y,label,23,BLUE); c.txt(1601,y,str(len(op['vertices']))+' 点',22,SOFT,False,'end')
        c.txt(1802,y,f'{op["perimeter_BU"]:.6f}',23,INK,False,'end')
    c.txt(1325,736,'控制面分配',28,INK,True)
    for name,x in [('短袖',1325),('短裤',1580)]:
        item=stats['pieces']['shirt' if name=='短袖' else 'shorts']
        n=item['face_count'];a=item['interior_candidate_faces'];b=n-a
        c.txt(x,793,f'{name}    {n} 面',22,BLUE,True)
        c.box(x,825,215,18,'#d19a5b',0); c.box(x,825,215*a/n,18,SEA,0)
        c.txt(x,880,f'内部 {a}  /  边缘 {b}',19,SOFT)
    c.line([(1325,925),(1800,925)],RULE,1.5)
    c.txt(1325,981,'开口保护',27,INK,True)
    c.txt(1325,1044,'按相邻边向内留两圈，逐件扣除。',23,BLUE)
    c.txt(1325,1090,'另一层仍可覆盖该开口。',23,BLUE)
    c.txt(1325,1152,'两件合并后候选遮挡共 1,248 面。',23,BLUE)
    c.txt(1325,1198,'实际隐藏 0 面。',23,INK,True)
    c.txt(1325,1254,'衣缘随动作展开后需重新验证。',21,SOFT)
    c.line([(57,1353),(1845,1353)],RULE,2)
    for x,col,label in [(78,RUBY,'开口前缘'),(465,GOLD,'本件保护区'),(870,SEA,'本件内部候选区')]:
        c.line([(x,1407),(x+39,1407)],col,6);c.txt(x+58,1407,label,23,BLUE,True)
    c.txt(1836,1407,'上衣与短裤分开投影，比例相同。',22,SOFT,False,'end')
    c.finish()
if __name__=='__main__':chart(sys.argv[1] if len(sys.argv)>1 else 'K')
