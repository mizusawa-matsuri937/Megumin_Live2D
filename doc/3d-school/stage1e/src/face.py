"""School head: continuous cheek, recessed eye walls, lid and lip annuli.

All authorship dimensions are millimetres in the approved studio axes.
Only the mesh function converts them to metres. No bones, drivers or images.
"""
from math import pi, sin, cos, exp, hypot, atan2, sqrt
from bisect import bisect_right
from common import mat, mesh, tube, ball


# z, half width, front (without nose), back, exponent of the front quadrant.
# The area below the ears sweeps forward towards the chin.
_PROFILE = [
    (1237, 0, -96, -96, 2.0),
    (1237.25, 2.85, -97.7, -93.2, 2.0),
    (1238, 6.1, -99.0, -89.5, 2.0),
    (1241, 12.5, -100.5, -77, 2.0),
    (1246, 21.8, -101.5, -58, 2.0),
    (1252, 31.5, -102.9, -37, 2.08),
    (1258, 39.5, -104.6, -21, 2.14),
    (1264, 46.5, -106.5, -6, 2.22),
    (1270, 52, -107.2, 8, 2.31),
    (1278, 59.6, -109.5, 23, 2.44),
    (1286, 66, -111.2, 34, 2.57),
    (1296, 72.3, -109.3, 46, 2.52),
    (1304, 76, -109.2, 54, 2.49),
    (1316, 80.3, -109.6, 63, 2.44),
    (1330, 84.0, -110.5, 71, 2.40),
    (1347, 86.7, -111.3, 78.5, 2.42),
    (1363, 88.7, -111.4, 83, 2.50),
    (1380, 89.0, -110.0, 86, 2.53),
    (1400, 86.5, -103.0, 86, 2.32),
    (1422, 80.1, -92, 81, 2.20),
    (1440, 70.4, -77, 70, 2.10),
    (1454, 58.8, -62, 58.5, 2.04),
    (1466, 44, -47, 43, 2.0),
    (1475, 28, -31, 26.5, 2.0),
    (1478.8, 14.3, -17, 12, 2.0),
    (1479.7, 7.2, -10, 4, 2.0),
    (1480, 0, -3, -3, 2.0),
]


def _fit(p, z):
    """Non-uniform piecewise cubic with monotone transverse slopes."""
    i = max(0, min(len(p)-2, bisect_right([r[0] for r in p], z)-1))
    a,b,c,d = p[max(i-1,0)],p[i],p[i+1],p[min(i+2,len(p)-1)]
    h = c[0]-b[0]
    t = min(1, max(0, (z-b[0])/h))
    out = []
    for j in range(1,len(b)):
        r = (c[j]-b[j])/h
        s = r if a is b else (b[j]-a[j])/(b[0]-a[0])
        u = r if c is d else (d[j]-c[j])/(d[0]-c[0])
        v = 2*s*r/(s+r) if s*r > 0 else 0
        w = 2*u*r/(u+r) if u*r > 0 else 0
        out.append((1-t)*b[j]+t*c[j]+t*(1-t)*((1-t)*(v-r)+t*(r-w))*h)
    return out


import sculpt
_BASE_PROFILE=tuple(_PROFILE)
_PROFILE,_GUIDE=sculpt.guide('Z',_BASE_PROFILE)


def _base(x,z):
    section=_fit(_PROFILE,z)
    width,front,back,q=section
    mid,u=sculpt.marks(_GUIDE,section,x,z)
    return mid-(mid-front)*max(0.,1-u**q)**(1/q)


def _skin(x,z):
    width=_fit(_PROFILE,z)[0]
    u=min(1.,abs(x)/max(.00001,width))
    y=_base(x,z)-sculpt.relief(_GUIDE,x,z,u)
    if _GUIDE[0]>=11 and 1238<z<1308:
        y=sculpt.commissure(_fit(_PROFILE,z),_GUIDE,x,z,y)
    return y


def _lens(x,z):
    t=_GUIDE[-1]
    if _GUIDE[0]>=6:
        # Decouple vertical corneal curvature from the upper orbital rim.
        # The lens remains behind the cheek in a glancing view.
        a=abs(x)
        depth=_skin(a,z)+2.45-2.45*exp(-((a-44.5)/17.5)**2-((z-1329)/14.)**2)
        off=(.31 if _GUIDE[0]==6 else 1.06)
        delta=.14*(z-1329.6)+off+.63*exp(-((a-36)/10)**2)
        if _GUIDE[0]>=8:
            delta=(.175*(z-1329.6)+.94+1.15*exp(-((a-34)/11.5)**2))
            delta+=1.06*exp(-((a-49.)/10.5)**2)
            if _GUIDE[0]==9:delta+=.91*exp(-((a-41.)/15.)**2)
            if _GUIDE[0]>=10:
                delta+=.90*exp(-((a-45.)/14.0)**2)-.047*(z-1329.6)
                delta+=.53*exp(-((a-53.)/11.)**2)
        if _GUIDE[0]>=15:
            depth+=1.92*exp(-((a-65)/16.8)**2-((z-1351.)/14.)**2)
        if _GUIDE[0]>=21:
            depth-=(2.65 if _GUIDE[0]==21 else 3.75)*exp(-((a-62.)/11.8)**2-((z-1340.)/10.5)**2)
        if _GUIDE[0]>=23:
            depth+=2.70*exp(-((a-25)/12.5)**2-((z-1340.)/9.2)**2)
            depth+=.30*exp(-((a-46.)/14.5)**2-((z-1332.)/17.)**2)
        return depth+delta*exp(-((a-44)/20.)**4-((z-1329)/20.)**4)
    if _GUIDE[0]>=4:
        return _skin(x,z)+2.45-2.45*exp(-((abs(x)-44.5)/17.5)**2-((z-1329)/14.0)**2)
    return _skin(x,z)+1.95-(3.70-.64*t)*exp(-((abs(x)-44.5)/17.)**2-((z-1329)/14.0)**2)


def _mix(a,b,f):
    return tuple(u*(1-f)+v*f for u,v in zip(a,b))


def _colour(a,b,x):
    rgb = _mix(bytes.fromhex(a[1:]),bytes.fromhex(b[1:]),min(1,max(0,x)))
    return '#'+''.join('%02x'%round(c) for c in rgb)


def _mat(name, rgb, shade=0., ink=.03):
    return mat('Face.'+name,rgb,shade=shade,ink=ink)


class _Part:
    def __init__(self):
        self.V=[]; self.F=[]; self.I=[]
    def v(self,p):
        self.V.append(tuple(p))
        return len(self.V)-1
    def f(self,idx,m=0):
        self.F.append(tuple(idx))
        self.I.append(m)
    def strip(self,a,b,m=0,flip=False,loop=True):
        for i in range(len(a) if loop else len(a)-1):
            j=(i+1)%len(a)
            face=(a[i],a[j],b[j],b[i])
            self.f(face[::-1] if flip else face,m if type(m)==int else m(i,j))
    def finish(self,name,mats):
        return mesh('Face.'+name,self.V,self.F,mats,mids=self.I)


def _path(p,steps=4,closed=False):
    """Catmull-Rom interpolation, for decorative outlines."""
    n=len(p)
    for i in range(n if closed else n-1):
        a,b,c,d = [p[j%n] if closed else p[max(0,min(j,n-1))] for j in (i-1,i,i+1,i+2)]
        for k in range(steps):
            t=k/steps
            yield tuple(v + .5*t*(w-u+t*(2*u-5*v+4*w-r+t*(3*(v-w)-u+r))) for u,v,w,r in zip(a,b,c,d))
    if not closed:yield p[-1]


def _intersect(frame,center,contour):
    """Carry radial correspondence from the surrounding grid to an anatomical ring."""
    cx,cz = center
    poly = list(_path(contour,6,True))
    result=[]
    for x,z in frame:
        dx=x-cx;dz=z-cz
        for (a,b),(c,d) in zip(poly,poly[1:]+poly[:1]):
            m=dx*(d-b)-dz*(c-a)
            if abs(m)<1e-9:continue
            t=((a-cx)*(d-b)-(b-cz)*(c-a))/m
            u=((a-cx)*dz-(b-cz)*dx)/m
            if t>0 and -.000001<=u<=1.000001:
                result.append((cx+t*dx,cz+t*dz))
                break
        else:raise RuntimeError('Unresolved aperture')
    return result


def _orbit(g,outer,side):
    p=[(g.V[i][0]*side,g.V[i][2]) for i in outer]
    a=[(25.0,1328.5),(26.7,1334.7),(31.4,1339.6),(39,1343.2),
       (48,1345.2),(57,1345.6),(64,1344.2),(69.0,1341.4),(69.0,1336.1),
       (67.2,1328.5),(62.5,1321.1),(54.5,1314.3),(46.0,1311.25),
       (38.0,1311.9),(31.1,1315.7),(27.4,1320.8)]
    center=(46,1328.5)
    ap=_intersect(p,center,a)
    prev=outer
    for w,delta in [(.25,0),(.48,0),(.67,0),(.82,.05),(.935,-.16),(.982,-.32),(1.,-.10)]:
        ring=[]
        for u,v in zip(p,ap):
            x,z=_mix(u,v,w);ring.append(g.v((x*side,_skin(x,z)+delta,z)))
        g.strip(prev,ring,flip=side<0)
        prev=ring
    lid=prev
    # Wall turns behind the aperture. The lens is a separate sealed element.
    for w,delta,m in [(.995,.75,1),(1.01,2.1,1),(1.08,6,2),(1.13,13,2),(.62,18,2)]:
        ring=[]
        for pt in ap:
            x,z=_mix(center,pt,w);ring.append(g.v((side*x,_skin(x,z)+delta,z)))
        start=len(g.F)
        g.strip(prev,ring,m,flip=side<0)
        if _GUIDE[0]>=19:
            # Continue the pale medial lid into the canthus. Keep the
            # waterline and socket color behind the lash on the outer side.
            for j in range(len(ring)):
                centre=sum((abs(g.V[k][0]) for k in g.F[start+j]))/4
                if max(abs(g.V[k][0]) for k in g.F[start+j])<36.5:g.I[start+j]=0
                if _GUIDE[0]>=21 and centre>=56:
                    # A softly turned upper eyelid. Pink remains on the lower rim only.
                    if sum(g.V[k][2] for k in g.F[start+j])>4*1332:g.I[start+j]=0
        prev=ring
    pole=g.v((side*46,_skin(46,1328.5)+21,1328.5))
    for i in range(len(prev)):
        t=(prev[i-1],prev[i],pole);g.f(t if side>0 else t[::-1],2)
    return lid


def _lips(g,outer):
    # Matched corners. The outer rings support cheek motion, the inner rings continue
    # into an oral vestibule instead of terminating at a line across the face.
    p=[(g.V[i][0],g.V[i][2]) for i in outer]
    inner_width=18.45 if _GUIDE[0]>=15 else 17.6
    rim=[];angles=[]
    for x,z in p:
        t=atan2((z-1270)/12,x/(_fit(_PROFILE,z)[0]*36/85))
        angles.append(t)
        u=cos(t)
        rim.append((inner_width*u,1270+.46*sin(t)))
    prev=outer
    supports=[(.22,0),(.46,.03),(.65,.05),(.80,-.02),(.90,-.08),(.97,-.10),(.997,-.08),(1,.02)]
    if _GUIDE[0]>=13:
        supports=[(.05,0),(.10,0),(.16,0),(.22,.002),(.28,.005),(.34,.009),
                  (.40,.012),(.46,.014),(.52,.015),(.58,.015),(.65,.010),
                  (.72,0),(.80,-.015),(.86,-.039),(.90,-.064),(.94,-.09),
                  (.97,-.11),(.997,-.09),(1,.02)]
    for w,off in supports:
        ring=[]
        for q,r in zip(p,rim):
            x,z=_mix(q,r,w)
            # Soft saturation at each commissure keeps a continuous
            # tangent through the corner where the support rings turn.
            u=abs(x)/inner_width
            # Ease the outward cheek supports gradually. A hard plateau at
            # w=.5 turns one upper quadrangle almost edge-on in front view.
            z+=w*w*(3-2*w)*3.05*u**5*(2/(1+u**20))**.25
            ring.append(g.v((x,_skin(x,z)+off,z)))
        g.strip(prev,ring,3 if w>=.997 else 0)
        prev=ring
    edge=prev
    # A paired inner lip seal keeps the teeth out of the neutral silhouette
    # from below while preserving distinct upper and lower edges for editing.
    for rx,rz,y in [(inner_width,.105,1),(inner_width,.105,2.25),(inner_width,1.5,3.1),(19.3,9,6),(21,11,12.5),(18,10,20),(12,7,25)]:
        ring=[]
        for t in angles:
            u=cos(t);xx=rx*u
            # Matching X/Z on both inner seal rings prevents upper/lower
            # walls crossing along either possible quad diagonal.
            bend=abs(u)**5*(2/(1+u**20))**.25*max(0,1-max(0,y-2.25)/6)
            if _GUIDE[0]>=10 and y<=2.25:
                # A slight step behind the visible seam closes through-rays.
                rz=.028
                offset=.36*min(1.,y-1.)
            else:offset=0.
            zz=1270+rz*sin(t)+3.05*bend+offset
            ring.append(g.v((xx,_skin(xx,zz)+y,zz)))
        g.strip(prev,ring,3 if y<3.2 else 4);prev=ring
    pole=g.v((0,-81,1270))
    for i in range(len(prev)):g.f((prev[i-1],prev[i],pole),4)
    return edge


def _head():
    g=_Part()
    palette=[_mat('Porcelain','#FCEEE2',.20,.44),_mat('EyeWaterline','#F3B9A4',.12),
             _mat('Socket','#BD7366',.14),_mat('LipSeam','#602A28'),
             _mat('Vestibule','#7B3336',.18)]
    blush=7
    for j in range(1,blush+1):
        palette.append(_mat('Blush%02d'%j,_colour('#FCEEE2','#FAD5C9',j/blush),.18,.4))
    levels=[1237.075,1237.25,1237.55,1238,1238.7,1239.5,1241,1242,1243,1244.5,1246,1248,1250,1252,1254,1256,1258,1261,1264,1267,1270,1273,1276,1279,1282,
        1285,1288,1291,1294,1296,1298,1300,1302,1304,1306,1308,1310,1313,1316,1319,
        1323,1327,1331,1335,1339,1343,1347,1351,1355,1360,1365,1371,1377,1384,1392,1400,
        1408,1416,1424,1432,1440,1447,1454,1460,1466,1471,1475,1477,1478.8,1479.7]
    ux=[x/85 for x in [0,3,6,9,12,15,18,21,24,27,30,33,36,39,42,45,48,51,54,57,60,
        63,66,69,72,75,77.6,80,82,83.6,84.42,84.88,85]]
    side=len(ux)-1;nb=36;last=2*side+nb
    grid={}
    def idx(i,j):
        i=(i+side)%last-side
        key=i,j
        if key not in grid:
            z=levels[j]
            w,front,back,q=_fit(_PROFILE,z)
            if i<=side:
                x=ux[abs(i)]*w*(1 if i>=0 else -1)
                y=_skin(x,z)
            else:
                t=pi*(i-side)/nb;cy=sculpt.marks(_GUIDE,(w,front,back,q),w,z)[0]
                x=w*cos(t);y=cy+(back-cy)*sin(t)
            grid[key]=g.v((x,y,z))
        return grid[key]
    holes=[(4,28,levels.index(1296),levels.index(1360),1),
           (-28,-4,levels.index(1296),levels.index(1360),-1),
           (-12,12,levels.index(1258),levels.index(1282),0)]
    for j,z in enumerate(levels[:-1]):
        for i in range(-side,last-side):
            if any(a<=i<b and c<=j<d for a,b,c,d,s in holes):continue
            g.f((idx(i,j),idx(i+1,j),idx(i+1,j+1),idx(i,j+1)))
    for j,z,y in [(0,1237,_PROFILE[0][2]),(len(levels)-1,1480,-3)]:
        p=g.v((0,y,z))
        for i in range(-side,last-side):
            f=(idx(i,j),idx(i+1,j),p);g.f(f if j else f[::-1])
    groups={}
    for a,b,c,d,s in holes:
        frame=([idx(i,c) for i in range(a,b)]+[idx(b,j) for j in range(c,d)]+
               [idx(i,d) for i in range(b,a,-1)]+[idx(a,j) for j in range(d,c,-1)])
        if s<0:frame=frame[::-1]
        if s:groups['LidRim.'+('L' if s>0 else 'R')]=_orbit(g,frame,s)
        else:groups['LipRim']=_lips(g,frame)
    for i,f in enumerate(g.F):
        if g.I[i]!=0:continue
        x,y,z=[sum(g.V[j][k] for j in f)/len(f) for k in range(3)]
        if y>-50 or not 1274<z<1327:continue
        v=exp(-((abs(x)-53)/18)**2-((z-1302)/12.6)**2)
        step=round(v*blush)
        if step:g.I[i]=4+step
    ob=g.finish('Head',palette)
    for name,ids in groups.items():
        ob.vertex_groups.new(name=name).add(ids,1,'REPLACE')
    ob['AxisNote']='Stage 0 A pose | +Z up, -Y front, +X character left'
    ob['Topology']='Paired eye loops, orbital walls, closed lip rings, inner vestibule'
    ball('Face.UpperTeeth',(0,-99,1275.6),(14.1,2.6,3.8),_mat('Teeth','#FFF7F1',.1),24,10)
    ball('Face.Tongue',(0,-93.85,1266.35),(12.8,4.7,2.40),_mat('Tongue','#D96776',.13),24,10)


def _lens_mark(name,x,z,w,h,depth,matl):
    g=_Part()
    def pt(u,v,r):return g.v((u,_lens(u,v)-r,v))
    pole=pt(x,z,depth)
    rings=[]
    for radius,r in [(.77,depth*.95),(1,depth*.65),(.96,-.30),(.6,-.45)]:
        ring=[pt(x+radius*w*cos(i*pi/10),z+radius*h*sin(i*pi/10),r) for i in range(20)]
        if rings:g.strip(rings[-1],ring,flip=True)
        else:
            for i in range(20):g.f((pole,ring[i-1],ring[i]))
        rings.append(ring)
    end=pt(x,z,-.50)
    for i in range(20):g.f((end,ring[i],ring[i-1]))
    return g.finish(name,[matl])


def _eye(s):
    tag='.L' if s>0 else '.R'
    g=_Part()
    palette=[_mat('PupilGlow','#DB8983'),_mat('Pupil','#4A121C'),
             _mat('PupilRing','#732729'),_mat('Ruby','#E04D59'),
             _mat('Flame','#FA565E'),_mat('Cherry','#FF797B'),
             _mat('Wine','#8F3949'),_mat('Garnet','#772135'),
             _mat('Limbus','#501119'),_mat('LowerRim','#9F3F43'),
             _mat('Sclera','#FFFEFC'),_mat('Penumbra','#E5DFE1'),
             _mat('UpperShadow','#D7CBCD'),_mat('Silk','#BA4051')]
    # The glints and warm reflected light sit on one sealed convex sclera.
    n=48
    sections=[(2.05,5.2,0),(3.20,6.9,1),(4.3,8.25,1),(5.5,9.2,2),
              (7.0,10.8,3),(8.2,12.4,4),(10.3,14.1,4),(11.6,15.6,4),
              (12.45,16.95,3),(13.7,18.15,8),(15.7,19.5,10),
              (18.3,21.2,10),(21.7,23.0,10),(25.5,24.6,10),(29.1,25.6,10)]
    cx=44.5;cz=1329.6
    p=g.v((s*cx,_lens(cx,cz),cz))
    prev=[]
    for l,(w,h,m) in enumerate(sections):
        ring=[]
        for i in range(n):
            t=2*pi*i/n
            if l>=3:
                j=min(i,24-i) if i<=24 else min(i-24,48-i)
                t-=.17*max(0,1-j/12)*cos(t)
                if l>=9 and i<=24:
                    # Shared contour for the grey cast shadow beneath the upper eyelid.
                    u=min(i,24-i)
                    top=.445*18.15/h
                    mid=.675*18.15/h
                    if u<=4:t=-.17+(top+.17)*u/4
                    elif u<=6:t=top+(mid-top)*(u-4)/2
                    else:t=mid+(pi/2-mid)*(u-6)/6
                    if i>12:t=pi-t
            x=cx+w*cos(t);z=cz+h*sin(t)
            if l==9:z-=.18
            ring.append(g.v((x*s,_lens(x,z),z)))
        for i in range(n):
            j=(i+1)%n
            t=2*pi*(i+.5)/n
            x=cx+w*cos(t);z=cz+h*sin(t)
            f=(prev[i],ring[i],ring[j],prev[j]) if prev else (p,ring[i],ring[j])
            a=m
            if l>=10:a=12 if 6<=i<18 else (11 if 4<=i<20 else 10)
            elif l==9:a=9 if z<1321 else 8
            elif 3<=l<=8:
                if i<24:a=6 if l<8 else 7
                elif l in (4,5,6) and i in (27,30,41,44):a=5
                elif l==3:a=2
                elif l==8:a=13
            g.f(f if s>0 else f[::-1],a)
        prev=ring
    for w,h,b in [(28,24,3),(24,21,7),(15,15,11)]:
        ring=[]
        for i in range(n):
            t=2*pi*i/n;x=cx+w*cos(t);z=cz+h*sin(t)
            ring.append(g.v((x*s,_lens(x,z)+b,z)))
        g.strip(prev,ring,11,flip=s>0);prev=ring
    end=g.v((s*cx,_lens(cx,cz)+12,cz))
    for i in range(n):
        f=(end,ring[i],ring[i-1]);g.f(f if s>0 else f[::-1],11)
    g.finish('Iris'+tag,palette)
    _lens_mark('Catch'+tag,cx*s+7.05,1338.8,3.95,2.75,.60,_mat('Catchlight','#FFFFFF'))
    _lens_mark('Spark'+tag,cx*s+6.0,1335.3,1.03,.8,.39,_mat('Catchlight','#FFFFFF'))
    _lens_mark('Bounce'+tag,cx*s,1316.3,6.86,3.62,.35,_mat('Apricot','#FFADA5'))
    _lens_mark('Tick'+tag,cx*s-10.4,1320.8,1.83,1.05,.39,_mat('Catchlight','#FFFFFF'))


def _stroke(n,pp,mats,side,steps=4):
    # A solid swept, tapered, narrow band follows the skin. Per-station
    # columns are x, z, half width, depth in front of the base.
    g=_Part()
    path=list(_path(pp,steps))
    prev=[]
    for j,(x,z,r,d) in enumerate(path):
        a=path[max(0,j-1)];b=path[min(len(path)-1,j+1)]
        u=b[0]-a[0];v=b[1]-a[1];l=max(.00001,hypot(u,v));u/=l;v/=l
        ring=[]
        r=max(.036,r)
        for k in range(8):
            t=k*pi/4;dx=x+r*cos(t)*v;dz=z-r*cos(t)*u
            y=_skin(dx,dz)-d+min(r*.57,.55)*sin(t)
            ring.append(g.v((dx*side,y,dz)))
        if j:
            m=0 if len(mats)==1 else (1 if x<34 else (2 if x>62 else 0))
            g.strip(prev,ring,m,flip=side<0)
        else:g.f(ring if side<0 else ring[::-1])
        prev=ring
    g.f(ring[::-1] if side<0 else ring)
    return g.finish(n,mats)


def _brow_and_lid(s):
    tag='.L' if s>0 else '.R'
    lashes=[_mat('Lash','#382323',.14),_mat('LashInner','#64504B',.15),_mat('LashAuburn','#632825',.15)]
    _stroke('Lash'+tag,[(24,1329,.07,.55),(25.9,1335.0,.98,.95),(30.6,1340.5,1.95,1.45),
        (39,1345.6,2.95,1.8),(49,1348.2,3.37,2.0),(58,1348.5,3.62,2.04),
        (66,1347.5,3.89,1.9),(71,1345.4,3.32,1.6),(75.8,1345.9,.08,.57)],lashes,s)
    _stroke('Taper'+tag,[(65.6,1346.5,1.6,1.54),(70.3,1343.0,2.56,1.8),
        (69.6,1336,1.53,1.24),(66,1326,.07,.47)],lashes,s)
    _stroke('LashTip'+tag,[(24,1340,.045,.31),(29,1344,.73,.72),
        (36,1347.2,1.36,.96),(46,1349.5,.4,1.0)],lashes,s)
    _stroke('Fold'+tag,[(23,1348,.06,.20),(27,1352.4,.69,.27),
        (35,1355.4,.62,.27),(43,1357.3,.04,.2)],[_mat('Fold','#AC6057')],s)
    _stroke('Brow'+tag,[(18.8,1377.2,.13,.57),(25,1380.9,1.08,.75),
        (37,1385.5,1.33,.97),(49,1387.9,.97,.87),(61.4,1389,.12,.42)],[_mat('Brow','#3C2425')],s)
    for i in [-1,0,1]:
        x=55.8+i*4.05
        _stroke('BlushTick'+tag+str(i),[(x-1,1307,.08,.20),(x,1305,.42,.32),(x+1,1303,.07,.19)],
                [_mat('Rose','#EDAD9C')],s,3)
    x=s*61.5;z=1309.1
    ball('Face.CheekSpark'+tag,(x,_skin(x,z)-.37,z),(.92,.71,.91),_mat('Fleck','#FFF9EF'),12,6)


def _ear(s):
    tag='.L' if s>0 else '.R'
    g=_Part()
    def pinna(x,z,offset):
        return (s*(89.7+.69*x-.65*offset),-11.5+1.05*x+.05*z+.68*offset,1322+z)
    rings=[]
    for f,offset in [(1,0),(.94,-4.0),(.77,-5.1),(.68,-4),(.57,-1.9),(.46,.2),(.34,.76),(.19,.85)]:
        ids=[]
        for i in range(32):
            t=2*pi*i/32
            z=f*18.2*sin(t);x=f*11.8*cos(t)*(1+.17*sin(t))+.18*z
            x+=max(0,1-f)*(.12*z-.4)
            ids.append(g.v(pinna(x,z,offset)))
        if rings:g.strip(rings[-1],ids,1 if f==.57 else (2 if f<=.46 else 0),flip=s<0)
        rings.append(ids)
    p=g.v(pinna(-.4,0,.85))
    for i in range(32):
        f=(p,ids[i-1],ids[i]);g.f(f if s>0 else f[::-1],2)
    prev=rings[0]
    for rad,offset in [(.94,4),(.78,7),(.46,10)]:
        ids=[]
        for i in range(32):
            t=2*pi*i/32;z=rad*18.2*sin(t);x=rad*11.8*cos(t)*(1+.17*sin(t))+.18*z
            ids.append(g.v(pinna(x,z,offset)))
        g.strip(prev,ids,0,flip=s>0);prev=ids
    p=g.v(pinna(0,0,11.8))
    for i in range(32):
        f=(p,ids[i],ids[i-1]);g.f(f if s>0 else f[::-1],0)
    g.finish('Ear'+tag,[_mat('Ear','#FCE8D9',.39,.5),_mat('Helix','#D2937F',.23),_mat('Concha','#F1BDA6',.21)])
    helix=list(_path([(4.6,3.6,-.9,.1),(3.7,4.2,-.1,.8),(.3,3.4,.1,.9),
                     (-2,.3,-.1,1.0),(-1.9,-2.3,-.22,.76),(-.7,-3.8,-.21,.07)],3))
    tube('Face.Antihelix'+tag,[pinna(x,z,h) for x,z,h,r in helix],[r for x,z,h,r in helix],
         _mat('Antihelix','#D48E7A',.22,.48),sides=6)


def _profile_delta(objects, mm):
    """A3. Translate the oral and nasal cores, smoothly blending out to the cheeks.

    X and Z stay invariant. The vestibule, tongue and teeth receive the same
    displacement as the lip seam. Posterior skull, chin point and irises stay put.
    """
    def ramp(t):
        t=max(0.,min(1.,t))
        return t*t*(3.-2.*t)
    for ob in objects:
        if ob.type!='MESH':continue
        for v in ob.data.vertices:
            x,y,z=v.co*1000
            a=ramp((z-1280.)/20.)
            half=24.-11.*a
            outer=61.-31.*a
            lat=ramp((outer-abs(x))/(outer-half))
            vert=ramp((z-1237.)/23.)*ramp((1330.-z)/21.)
            depth=ramp((-y-56.)/24.)
            v.co.y-=mm*.001*lat*vert*depth
        ob.data.update()


def build(profile_shift=0.,variant='Z'):
    global _PROFILE,_GUIDE
    _PROFILE,_GUIDE=sculpt.guide(variant,_BASE_PROFILE)
    import bpy
    before=set(bpy.data.objects)
    _head()
    bpy.data.objects['Face.Head']['1E geometry']=variant
    for s in [-1,1]:
        _eye(s);_brow_and_lid(s);_ear(s)
    _stroke('NoseInk',[(.29,1298.8,.05,.3),(.0,1297.1,.54,.32),(.16,1295.6,.06,.2)],
            [_mat('Nose','#AF6156')],1,3)
    _stroke('NoseGleam',[(2.1,1312,.06,.25),(3.4,1308,1.44,.3),(3.6,1304,1.75,.5),(2.7,1301,.14,.22)],
            [_mat('NoseGleam','#FFF9F3')],1,3)
    if _GUIDE[0]>=4:
        sculpt.settle(set(bpy.data.objects)-before,_GUIDE)
    if profile_shift:
        _profile_delta(set(bpy.data.objects)-before,float(profile_shift))
