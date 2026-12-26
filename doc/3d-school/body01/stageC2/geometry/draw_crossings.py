"""Section locators and orthographic projections of the exact crossing segments."""
from draw_sections import Plot,Geometry,np,json,subprocess,D,ink,muted,red,outline,gray,blue,card

def chart():
    g=Geometry()
    details=json.loads((D/'verified_segments.json').read_text())
    P=Plot("crossings",2100,1516,"C01   两处局部自交","全模静态检查    /    4,984,074 个有效三角面")
    P.label(56,160,"上排用横截面标出位置，前方朝下。下排为涉事三角面的局部正交投影，红线表示两面实际穿越的线段。",30)
    for idx,(name,title) in enumerate([("right_leg","角色右腿后侧附近"),("left_cord","角色左侧莓红编绳附近")]):
        left=56+1006*idx;mid=left+491
        P.box(left,211,982,1130)
        block=details[name]
        hits=np.asarray([s['xyz'] for s in block['segments']])
        triangles=np.asarray([s['xyz'] for s in block['triangles'].values()])
        x,y,z=block['average_crossing_endpoint_xyz']
        P.label(left+37,273,title,37,ink,True)
        P.label(left+940,273,"Z %.6f"%z,29,muted,True,1)
        profile=g.horizontal(z)
        f0=[1950,2330][idx];xmid=[.024,.031][idx]
        xy=lambda u,v:(mid+u*f0,510+(v-xmid)*f0)
        P.paths(profile,xy,[left+35,322,912,371],3)
        P.dot(*xy(y,x),red,10)
        P.scale(left+39,699,.02,f0)
        P.line(left+35,743,left+947,743)
        if name=='right_leg':
            basis=np.array([[np.sqrt(1-.05**2),.05,0],[0,0,1]])
        else:
            basis=np.array([[0,1,0],[0,0,1]])
        t=triangles@basis.T
        h=hits@basis.T
        edges=t.reshape(-1,2)
        span=np.ptp(edges,axis=0)
        center=(edges.min(0)+edges.max(0))/2
        fac=min(750/span[0],347/span[1])
        def project(uv):
            p=(uv-center)*fac
            return mid+p[0],959-p[1]
        seen=set()
        for tri in t:
            for j in range(3):
                start,end=project(tri[j]),project(tri[j-1])
                pair=tuple(sorted([start,end]))
                if pair not in seen:
                    P.line(*start,*end,outline,2.7)
                    seen.add(pair)
        for edge in h:
            P.line(*project(edge[0]),*project(edge[1]),red,6)
        for p in np.unique(h.reshape(-1,2),axis=0):
            P.dot(*project(p),red,6)
        P.scale(left+39,1176,[.00001,.0001][idx],fac)
        P.label(mid,1270,"%d 对相交，涉及 %d 面。最长交线 %.6f BU。"%(len(h),len(t),block['max_segment_length_BU']),32,ink,True,.5)
    P.label(56,1399,"穿透共 9 对。另有 202 个零面积面先行排除。正常共点、共边接触均单独计数。",30,ink,True)
    P.label(56,1460,"两处局部投影取向与尺度不同。交线长度为三维实测值，仅用于定位小范围折叠，不代表穿透深度或动作时的碰撞。",26,muted)
    return P.data

if __name__=='__main__':
    subprocess.run(['swift',str(D/'plot.swift')],input=json.dumps([chart()]).encode(),check=True)

