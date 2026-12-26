"""1F. A closed skull with two inset orbital walls and a continuous oral seal.
Static modelling coordinates in millimetres, Z up and front -Y.
"""
from math import pi,sin,cos,exp,hypot,atan2,sqrt
from common import mat,mesh,tube,ball
from sculpt import PROFILE as _PROFILE,section,skin as _skin,lens as _lens,smooth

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


# Medial canthus, top, lateral canthus and the full lower return.
APERTURE=((22.8,1336.4),(25.1,1344.55),(30.6,1350.03),(38.1,1352.6),
          (45.6,1352.8),(55.2,1350.5),(62.8,1345.7),(66.3,1340.3),
          (65.95,1335.15),(62.4,1329.6),(56.3,1323.3),(49.4,1319.7),
          (41,1318.45),(33,1319.4),(27.5,1322),(24.4,1328.1))

def _margin(x,z):
    return _lens(x,z)-.86-.65*smooth((z-1336)/13)

def _orbit(g,outer,side):
    p=[(side*g.V[i][0],g.V[i][2]) for i in outer]
    center=(44,1334.)
    ap=_intersect(p,center,APERTURE)
    prev=outer
    # Surface support and a continuous turn over the free edge of the lid.
    for t in (.065,.13,.20,.27,.345,.42,.495,.57,.645,.72,.79,.86,.92,.965,.99,1.):
        ring=[]
        for a,b in zip(p,ap):
            x,z=_mix(a,b,t)
            v,w=b
            delta=_margin(v,w)-_skin(v,w)
            radius=hypot(x-44,(z-1334)*1.23)
            wing=hypot(v-44,(w-1334)*1.23)
            weight=smooth(1-(radius-wing)/15.8)
            y=_skin(x,z)+weight*delta
            y-=.45*exp(-((1-t-.05)/.057)**2)
            ring.append(g.v((side*x,y,z)))
        g.strip(prev,ring,flip=side<0)
        prev=ring
    lid=prev
    for t,d,m in ((.999,.46,0),(1.004,1.4,0),(1.025,3.5,1),
                  (1.065,7,1),(1.09,13,2),(.96,18,2),(.64,23,2)):
        ring=[]
        for a in ap:
            x,z=_mix(center,a,t)
            ring.append(g.v((x*side,_margin(x,z)+d,z)))
        g.strip(prev,ring,m,flip=side<0)
        prev=ring
    pole=g.v((side*44,-68,1334))
    for i in range(len(prev)):
        f=(prev[i-1],prev[i],pole)
        g.f(f if side>0 else f[::-1],2)
    return lid

def _lips(g,outer):
    p=[(g.V[i][0],g.V[i][2]) for i in outer]
    cz=1271.9
    angles=[atan2((z-cz)/13,x/(section(z)[0]*.52)) for x,z in p]
    rim=[(18.1*cos(a),cz+.51*sin(a)) for a in angles]
    prev=outer
    for t in (.06,.12,.18,.24,.30,.36,.42,.48,.54,.60,.66,.72,.78,.84,.895,.94,.972,.992,1.):
        ring=[]
        for a,b in zip(p,rim):
            x,z=_mix(a,b,t)
            k=abs(x)/18.1
            z+=2.92*smooth(t)*k**3.65*(2/(1+k**14.6))**.25
            offset=-.13*exp(-((t-.96)/.05)**2)+.16*smooth((t-.992)/.008)
            ring.append(g.v((x,_skin(x,z)+offset,z)))
        g.strip(prev,ring,3 if t>=.992 else 0)
        prev=ring
    edge=prev
    for rx,rz,d in [(18.1,.028,.95),(18.1,.028,1.56),(18.1,.035,2.24),(18.4,2,4.1),(20,7,8),(21,10,14),(17,9,22),(12,6,25)]:
        ring=[]
        for a in angles:
            x=rx*cos(a)
            k=abs(cos(a))
            bend=2.92*k**3.65*(2/(1+k**14.6))**.25*(1-smooth((d-2.1)/6))
            z=cz+rz*sin(a)+bend+.32*exp(-((d-1.56)/.25)**2)
            ring.append(g.v((x,_skin(x,z)+d,z)))
        g.strip(prev,ring,3 if d<5 else 4)
        prev=ring
    pole=g.v((0,-81,cz))
    for i in range(len(prev)):g.f((prev[i-1],prev[i],pole),4)
    return edge

def _head():
    g=_Part()
    palette=[_mat('Porcelain','#FCEEE2',.20,.43),_mat('Waterline','#F7CEBA',.17),
             _mat('Socket','#D59986',.24),_mat('LipSeam','#602A28'),
             _mat('Vestibule','#7B3336',.18)]
    for j in range(1,11):
        palette.append(_mat('Blush%02d'%j,_colour('#FCEEE2','#FBD4C7',j/10),.20,.41))
    levels=sorted(set([1237.05,1237.15,1237.38,1237.6,1238,1238.5,
        *range(1239,1260),*range(1260,1287,2),*range(1287,1318),*range(1318,1371,2),
        *range(1373,1466,3),*range(1466,1483,2),1483,1483.8,1484.6,1485.08,1485.35,1485.48]))
    # Matched front grid and rear semicircle with common temporal tangent.
    ux=[i/100 for i in range(0,97,2)]+[.976,.987,.994,.9985,1]
    side=len(ux)-1
    nb=60
    last=2*side+nb
    grid={}
    def idx(i,j):
        i=(i+side)%last-side
        key=i,j
        if key not in grid:
            z=levels[j]
            w,front,mid,back,q=section(z)
            if i<=side:
                x=ux[abs(i)]*w*(1 if i>=0 else -1)
                y=_skin(x,z)
            else:
                t=pi*(i-side)/nb
                # Bring the jaw plane under the ear. The temporal arch
                # and the nape have a separate, steeper return into the neck.
                angle=exp(-((z-1268)/24)**2)
                turn=.85*sin(t)**2+.175*sin(2*t)**2
                x=w*cos(t)*(1-turn*angle)
                y=mid+(back-mid)*sin(t)
            grid[key]=g.v((x,y,z))
        return grid[key]
    holes=[(6,47,levels.index(1301),levels.index(1366),1),
           (-47,-6,levels.index(1301),levels.index(1366),-1),
           (-26,26,levels.index(1259),levels.index(1286),0)]
    for j,z in enumerate(levels[:-1]):
        for i in range(-side,last-side):
            if any(a<=i<b and c<=j<d for a,b,c,d,s in holes):continue
            g.f((idx(i,j),idx(i+1,j),idx(i+1,j+1),idx(i,j+1)))
    for j,row in [(0,_PROFILE[0]),(len(levels)-1,_PROFILE[-1])]:
        pole=g.v((0,row[2],row[0]))
        for i in range(-side,last-side):
            f=(idx(i,j),idx(i+1,j),pole)
            g.f(f if j else f[::-1])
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
        if y>-34 or not 1272<z<1326:continue
        v=exp(-((abs(x)-52)/17.5)**2-((z-1304)/11.9)**2)
        step=round(v*10)
        if step:g.I[i]=4+step
    ob=g.finish('Head',palette)
    for name,ids in groups.items():ob.vertex_groups.new(name=name).add(ids,1,'REPLACE')
    ob['AxisNote']='1F | +Z up, -Y front, +X character left | mm converted to m'
    ob['Topology']='Orbital rims with turned walls, closed lips, independent mandibular underside'

def _ear(s):
    tag='.L' if s>0 else '.R'
    g=_Part()
    # Tilt the concha posterolaterally. The lower pole dives into the mandibular ramus.
    def pinna(u,z,d):
        return (s*(86.0+.52*u+.125*z-.935*d),12.1+.96*u+.041*z+.51*d,1322.85+z)
    profile=[(-15,-12),(-17.5,-1),(-17,9),(-13.8,19),(-6.4,27),(3.8,30.2),
             (12.1,28.1),(18.7,20.2),(20.4,9.6),(19.6,1.2),(16.3,-8.6),
             (9.5,-18.6),(.2,-27),(-8.8,-30.1),(-15.1,-26.4),(-16.4,-20.7)]
    curve=list(_path(profile[::-1],4,True))
    def ring(f,d):
        ids=[]
        for u,h in curve:
            # The antitragus and soft lobe have less depth than the upper rim.
            z=h*f+1.85*(1-f)
            x=u*f-1.3*(1-f)
            offset=d+2.6*exp(-((h+22)/12)**2)*(1-f)
            ids.append(g.v(pinna(x,z,offset)))
        return ids
    prev=outer=ring(1,0)
    for f,d,m in [(.986,-2.6,0),(.945,-4.55,0),(.884,-5.6,0),(.808,-5.35,0),
                  (.748,-4,0),(.696,-1.7,0),(.66,-.25,1),(.55,1.8,2),(.39,3.1,2),(.22,3.65,2)]:
        ids=ring(f,d)
        g.strip(prev,ids,m,flip=s<0)
        prev=ids
    pole=g.v(pinna(-1.3,1.85,3.8))
    for i in range(len(ids)):
        f=(pole,ids[i-1],ids[i])
        g.f(f if s>0 else f[::-1],2)
    prev=outer
    for rad,offset in [(.972,3.45),(.87,7),(.64,12.8),(.38,16.8)]:
        ids=ring(rad,offset)
        g.strip(prev,ids,0,flip=s>0)
        prev=ids
    pole=g.v(pinna(0,0,19.2))
    for i in range(len(ids)):
        f=(pole,ids[i],ids[i-1])
        g.f(f if s>0 else f[::-1])
    g.finish('Ear'+tag,[_mat('Ear','#FBE5D5',.47,.52),_mat('Helix','#DB9D88',.29),_mat('Concha','#F0BCA4',.29)])
    for idx,fold in enumerate([
       [(-12,6,1,.15),(-7,9,-.1,1.85),(-1,7.9,.33,2.38),(4,4,.66,2.55),
        (5.1,-2,.6,2.2),(2.4,-6.7,.8,1.9),(-4,-11.9,1.4,1.4),(-8.4,-12.5,1.5,.14)],
       [(-5.5,8.3,1,.36),(-1.6,12,.97,1.55),(3.8,14.9,1.2,1.26),(9.3,14.7,2,.1)],
       [(-15.1,-7,.1,.24),(-12.8,-5.6,-.95,2.1),(-10.1,-2.8,-.43,2.36),(-12.5,1.4,.9,.21)]]):
        arc=list(_path(fold,5))
        tube('Face.Antihelix'+tag+str(idx),[pinna(u,z,d) for u,z,d,r in arc],[r for u,z,d,r in arc],
             _mat('Antihelix','#F5CFB9',.39,.39),sides=10)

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
    sections=[(2.05,5.2,0),(3.20,6.9,1),(4.88,8.67,1),(5.5,9.2,2),
              (7.0,10.8,3),(8.2,12.4,4),(10.3,14.1,4),(11.6,15.6,4),
              (12.93,17.4,3),(14.2,18.9,8),(15.7,19.5,10),
              (18.3,21.2,10),(21.7,23.0,10),(24.9,23.6,10),(26.6,24.3,10)]
    cx=42.75;cz=1336.36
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
            behind=0
            if l>=10:
                bx,bz=_intersect([(x,z)],(cx,cz),APERTURE)[0]
                ext=hypot(x-cx,z-cz)-hypot(bx-cx,bz-cz)
                behind=min(12.4,.34*max(0,ext)**2)
            ring.append(g.v((x*s,_lens(x,z)+behind,z)))
        for i in range(n):
            j=(i+1)%n
            t=2*pi*(i+.5)/n
            x=cx+w*cos(t);z=cz+h*sin(t)
            f=(prev[i],ring[i],ring[j],prev[j]) if prev else (p,ring[i],ring[j])
            a=m
            if l>=10:a=12 if 6<=i<18 else (11 if 4<=i<20 else 10)
            elif l==9:a=9 if z<1326 else 8
            elif 3<=l<=8:
                if i<24:a=6 if l<8 else 7
                elif l in (4,5,6) and i in (27,30,41,44):a=5
                elif l==3:a=2
                elif l==8:a=13
            g.f(f if s>0 else f[::-1],a)
        prev=ring
    for w,h,b in [(27.5,24,17.5),(23,21,18),(15,15,19)]:
        ring=[]
        for i in range(n):
            t=2*pi*i/n;x=cx+w*cos(t);z=cz+h*sin(t)
            ring.append(g.v((x*s,_lens(x,z)+b,z)))
        g.strip(prev,ring,11,flip=s>0);prev=ring
    end=g.v((s*cx,_lens(cx,cz)+20,cz))
    for i in range(n):
        f=(end,ring[i],ring[i-1]);g.f(f if s>0 else f[::-1],11)
    g.finish('Iris'+tag,palette)
    _lens_mark('Catch'+tag,cx*s-6.60,1343.98,3.73,3.47,.42,_mat('Catchlight','#FFFFFF'))
    _lens_mark('Spark'+tag,cx*s-2.95,1340.65,.95,.85,.35,_mat('Catchlight','#FFFFFF'))
    _lens_mark('Bounce'+tag,cx*s+.45,1323.35,5.96,3.27,.25,_mat('Apricot','#FFADA5'))
    _lens_mark('Tick'+tag,cx*s+10.25,1326.35,1.55,1.25,.28,_mat('Catchlight','#FFFFFF'))


def _stroke(n,pp,mats,side,steps=4,surface=_skin):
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
            y=surface(dx,dz)-d+min(r*.57,.55)*sin(t)
            if n.startswith(('Lash.','Taper.')):
                # The upper row flares from the orbital rim, while the short
                # corner follows the scleral sidewall. Keep a continuous join.
                f=smooth((dx-45)/19)*smooth((dz-1338)/8)
                y-=1.78*f
                dz-=.86*smooth((dx-53)/16)
            # Turn the back half of each band inward to root the brow and
            # lash in the supporting surface. Leave just the ends tapered.
            if sin(t)>1e-4:
                blend=smooth(min(j,len(path)-1-j)/3)
                anchor=surface(dx,dz)+(.94 if surface==_lid else .34)
                y+=max(0,anchor-y)*sin(t)*blend
            ring.append(g.v((dx*side,y,dz)))
        if j:
            m=0 if len(mats)==1 else (1 if x<34 else (2 if x>62 else 0))
            g.strip(prev,ring,m,flip=side<0)
        else:g.f(ring if side<0 else ring[::-1])
        prev=ring
    g.f(ring[::-1] if side<0 else ring)
    return g.finish(n,mats)


def _lid(x,z):
    """Return the surface of the lid where a swept lash is rooted."""
    v,w=_intersect([(x,z)],(44,1334.),APERTURE)[0]
    dr=hypot(x-44,(z-1334)*1.23)-hypot(v-44,(w-1334)*1.23)
    return _skin(x,z)+smooth(1-dr/15.8)*(_margin(v,w)-_skin(v,w))-.31

def _brow_and_lid(s):
    tag='.L' if s>0 else '.R'
    lashes=[_mat('Lash','#382323',.16),_mat('LashInner','#684440',.16),_mat('LashAuburn','#552425',.16)]
    _stroke('Lash'+tag,[(22.8,1341.2,.05,.13),(24.7,1345.6,.91,.87),
         (29.1,1350.95,2.13,1.38),(37.4,1355.16,3.21,1.58),
         (45.15,1355.6,3.36,1.74),(55.75,1353.55,3.23,2.35),
         (62.00,1349.0,3.24,3.06),(66.8,1345.5,2.98,3.17),(71.0,1345.05,.057,4.05)],lashes,s,6,_lid)
    _stroke('Taper'+tag,[(62.5,1347.4,1.39,2.53),(66.95,1343.0,2.3,1.84),
         (66.45,1337.25,1.38,1.28),(63.8,1330.5,.06,.46)],lashes,s,6,_lid)
    _stroke('LashTip'+tag,[(22.25,1347.3,.04,.29),(26.75,1351.75,.66,.74),
        (32.9,1355.45,1.01,1.28),(39.0,1356.7,.2,1.3)],lashes,s,5,_lid)
    _stroke('Fold'+tag,[(21.2,1353.95,.055,.28),(25.5,1358.55,.62,.46),
        (33.1,1361.55,.77,.55),(41.5,1362.15,.05,.38)],[_mat('Fold','#AE6559')],s,5,_lid)
    _stroke('Brow'+tag,[(19.8,1376.55,.10,.61),(26,1379.15,1.02,.88),
        (37,1380.0,1.45,1.02),(49,1377.8,1.20,.91),(61.7,1370.5,.10,.42)],[_mat('Brow','#422626')],s,6)
    for i in [-1,0,1]:
        x=51.8+i*4.28
        _stroke('BlushTick'+tag+str(i),[(x-1.85,1303.1,.08,.22),(x,1305.7,.41,.32),(x+1.85,1308.3,.07,.24)],
                [_mat('Rose','#EAAC9B')],s,4)
    x=s*61.6;z=1309.2
    ball('Face.CheekSpark'+tag,(x,_skin(x,z)-.34,z),(.81,.66,.78),_mat('Fleck','#FFF9EF'),12,7)

def build(clay=False):
    _head()
    for side in (-1,1):_ear(side)
    if clay:return
    for side in (-1,1):
        _eye(side)
        _brow_and_lid(side)
    ball('Face.UpperTeeth',(0,-96,1276.8),(12.1,2.0,3.01),_mat('Teeth','#FFF7F1',.1),24,10)
    ball('Face.Tongue',(0,-94,1268.35),(12.8,4.7,2.40),_mat('Tongue','#D96776',.13),24,10)
    _stroke('NoseInk',[(.3,1301.4,.04,.31),(-.1,1299.1,.59,.42),(.42,1297.2,.06,.22)],
            [_mat('Nose','#B7695A')],1,4)
    _stroke('NoseGleam',[(1.9,1310.1,.07,.43),(2.36,1306.8,1.17,.57),(2.7,1304,1.32,.65),(2.24,1302.3,.1,.45)],
            [_mat('NoseGleam','#FFF9F3')],1,4)
