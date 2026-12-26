"""Removable school capelet. Shape control sections and all construction lengths in mm."""
from math import sin, cos, pi, floor, exp, sqrt
from bisect import bisect_left

from mathutils import Vector
from common import mat, mesh


# Half of an unrolled, asymmetric cross-section, starting behind the front clasp.
#            upper seam x/y/z          lower seam x/y/z     cord z
_SECTIONS = (
    (  0, -125, 1110,                0, -130, 1093,         1096),
    ( 23, -122, 1111,               24, -129, 1089,         1083),
    ( 51, -114, 1111,               55, -122, 1078,         1067),
    ( 85,  -96, 1110,               87, -108, 1068,         1054),
    (117,  -73, 1112,              119,  -88, 1060,         1045),
    (150,  -55, 1117,              154,  -67, 1054,         1040),
    (169,  -33, 1120,              187,  -46, 1050,         1039),
    (175,    0, 1119,              204,    0, 1045,         1037),
    (167,   32, 1118,              192,   45, 1031,         1031),
    (145,   51, 1112,              167,   65, 1013,         1023),
    (121,   65, 1104,              139,   77,  998,         1016),
    ( 94,   77, 1097,              108,   88,  982,         1010),
    ( 62,   87, 1091,               73,   96,  970,         1005),
    ( 32,   92, 1088,               37,  102,  959,         1002),
    (  0,   94, 1086,                0,  104,  956,         1001),
)
_N = len(_SECTIONS)-1


def _section(k):
    if k < 0 or k > _N:
        row = list(_SECTIONS[abs(k) if k < 0 else 2*_N-k])
        row[0] *= -1
        row[3] *= -1
        return row
    return _SECTIONS[k]


def _curve(u):
    i = floor(u)
    t = u-i
    rows = [_section(i+j) for j in (-1, 0, 1, 2)]
    return [b + .5*t*((c-a)+t*((2*a-5*b+4*c-d)+t*(3*(b-c)+d-a)))
            for a,b,c,d in zip(*rows)]


def _bell(x, w):
    return exp(-((x/w)**2))


def _seam(u, v):
    p,q,z, b,c,d, _ = _curve(u)
    return Vector((p+(b-p)*v, q+(c-q)*v, z+(d-z)*v))


def _position(u, v, offset=0):
    """Sewn volume, with shallow tension lines radiating out from the brooch."""
    side = 1 if u >= 0 else -1
    u = abs(u)
    p = _seam(u,v)
    tang = _seam(u+.004,v)-_seam(u-.004,v)
    out = Vector((tang.y,-tang.x,0)).normalized()
    edge = _bell(u-7,2.4)
    front = _bell(u-3,3.5)
    rear = _bell(u-_N,3.9)
    # Outer rolled fold, lightly pinched at the arm. The front roll narrows
    # into the brass clasp and the long back drape has a soft, shallow V.
    amt = (1-.75*_bell(u,.98))
    dip = _bell(v-(.495+.05*sin(u*.65)),.087)
    roll = _bell(v-.778,.161)
    puff = _bell(v-.255,.206)
    crease = _bell(v-(.44-.15*(1-rear)),.066)
    bulge = amt*(3.3*puff+3.4*roll-1.7*dip)
    bulge += edge*(4.8*roll+3.6*puff-3.2*dip)
    bulge += front*(1.4*roll + 1.1*puff - 1.6*crease)
    bulge += rear*(3.75*puff+1.2*roll-3.5*crease)
    bulge += 1.2*sin(2.8*u + .24*side)*sin(v*pi)*_bell(u-7,3.2)
    p += out*(bulge+offset)
    p.x *= side
    return p


def _courses(u):
    # Redistribute rows to let each shaded tuck run out to a point on the cloth.
    # Avoids screen-space shadows and keeps waistward and rear folds continuous.
    u=abs(u)
    if u<=3.75:
        t=(1-u/3.75)**1.15
        return [0,.035,.094,.184,.274,.335+.046*t,.374+.092*t,.38+.29*t,
                .477+.244*t,.498+.27*t,.596+.215*t,.70+.136*t,
                .793+.078*t,.887+.025*t,.94,.98,1]
    if u>=10.25:
        d=max(.027,1-((_N-u)/2.50)**1.4)
        a=.29
        b=.29+.205*d
        return [0,.035,.094,.18,a,a+.25*(b-a),a+.5*(b-a),a+.75*(b-a),b,
                .555,.619,.70,.793,.887,.94,.98,1]
    d=max(.025,1-abs((u-6.84)/2.75)**1.6)
    m=.486+.036*sin(u*.72)
    return [0,.035,.094,.184,.274,.335,.374,.40,m-.041*d,m+.041*d,.596,.70,.793,.887,.94,.98,1]


def _cloak():
    colors = [
        mat('Shawl · Honey', '#F5BE6C', .84, .8),
        mat('Shawl · Underfold', '#A16B42', .85, .63),
        mat('Shawl · Top selvedge', '#FFCF82', .76, .5),
        mat('Shawl · Bottom', '#BF804D', .85, .7),
        mat('Shawl · Fold', '#DE9E57', .86, .58),
        mat('Shawl · Rim', '#916643', .88, .7),
    ]
    n = 2*_N*4
    verts, faces, mids = [], [], []
    def add(face, mi):
        faces.append(face)
        mids.append(mi)
    for i in range(n):
        u = -_N + i*.25
        vv=_courses(u)
        # Rounded top and bottom, with a recessed, darker lining.
        for j, v in enumerate(vv):
            inset=.8 if j in (0,len(vv)-1) else 0
            verts.append(_position(u,v,-inset))
        for j,v in enumerate(reversed(vv)):
            inset=2.7 if j in (0,len(vv)-1) else 3.7
            verts.append(_position(u,v,-inset))
    row=2*len(vv)
    for i in range(n):
        u=abs(-_N+(i+.5)*.25)
        for j in range(row):
            q=(j+1)%row
            idx=i*row
            nxt=((i+1)%n)*row
            color=0
            if j==0:color=2
            elif j==len(vv)-2:color=3
            elif j==len(vv)-1:color=5
            elif j>=len(vv):color=1
            elif (j==8 and 4.00<u<9.75) or (j==14 and u<8.25):color=4
            elif j==6 and u<3.75:color=4
            elif u>11.5 and 4<=j<8:color=4
            add((idx+j,idx+q,nxt+q,nxt+j),color)
    mesh('Shawl_GoldCapelet',verts,faces,colors,mids=mids)


def _cord_base(u):
    # The braid hangs a little below the front hem and is attached over the
    # longer back panel. Follow the actual folded surface on the back.
    a=_curve(u)
    z=a[-1]
    v=min(1.,max(0.,(a[2]-z)/(a[2]-a[5])))
    rear=1.0/(1.0+exp(-5*(u-8.0)))
    p=_position(u,v,3.6+2.25*rear)
    # Wrap the sleeve tube at its widest part. Ease the front inward below
    # the two sidelocks. This lets both strands clear their pointed tips.
    p.x+=4.65*_bell(u-7.05, .99)
    p.y+=4.25*_bell(u,1.3) + 5.7*_bell(u-3.55,1.49) + 3.25*_bell(u-1.43,.65)
    p.z=z
    return p


def _braid():
    # Continuous, phase-matched garland. Front closure hidden by clasp.
    colors=[mat('Shawl · Crimson twist','#CC3061',.86,.62),
            mat('Shawl · Wine twist','#AA214F',.86,.58)]
    # Arc-length reparameterisation keeps the two braids at constant pitch.
    n=512
    path=[_cord_base(_N*i/n) for i in range(n+1)]
    arc=[0.]
    for a,b in zip(path,path[1:]):
        arc.append(arc[-1]+(a-b).length)
    half=arc[-1]
    def point(s):
        along=s%(2*half)
        rev=along>half
        if rev:along=2*half-along
        i=min(n,max(1,bisect_left(arc,along)))
        p=path[i-1].lerp(path[i],(along-arc[i-1])/(arc[i]-arc[i-1]))
        if rev:p.x*=-1.
        return p
    def basis(s):
        along=(point(s+2.2)-point(s-2.2)).normalized()
        side=along.cross(Vector((0,0,1))).normalized()
        up=side.cross(along).normalized()
        return along, side, up
    turns=round(2*half/33.)
    k=turns*14
    seg=7
    for strand in (0,1):
        verts,faces=[],[]
        spine=[]
        for i in range(k):
            s=i*2*half/k
            _,side,up=basis(s)
            twist=2*pi*turns*i/k+strand*pi
            mid=point(s)+4.17*(cos(twist)*side+sin(twist)*up)
            spine.append(mid)
        for i,mid in enumerate(spine):
            d=(spine[(i+1)%k]-spine[i-1]).normalized()
            u=d.cross(Vector((0,0,1))).normalized();v=u.cross(d)
            for j in range(seg):
                phi=2*pi*j/seg
                root=min(i,k-i)*2*half/k
                rad=4.03-1.75*_bell(root,13)
                verts.append(mid+rad*(cos(phi)*u+sin(phi)*v))
                a=i*seg;b=((i+1)%k)*seg; nxt=(j+1)%seg
                faces.append((a+j,b+j,b+nxt,a+nxt))
        mesh('Shawl_TwistedCord_'+str(strand+1),verts,faces,colors[strand])


def _ribbon(sign):
    colors=[mat('Shawl · Ribbon','#B02753',.84,.78),
            mat('Shawl · Ribbon reverse','#791738',.86,.67),
            mat('Shawl · Ribbon tuck','#9B244C',.85,.7),
            mat('Shawl · Ribbon edge','#BE315B',.82,.72)]
    verts,faces,mids=[],[],[]
    nu=10
    nt=14
    row=2*(nu+1)
    for i in range(nt+1):
        t=i/nt
        for back in (False,True):
            for j in range(nu+1):
                u=1-j/nu if back else j/nu
                x0=.28+(8.8+1.2*sign)*t**1.6
                x1=14+(33.5-1.7*sign)*t**1.15
                # V-cut tails flare toward the bottom, below the button.
                x=(x0+(x1-x0)*u)*sign
                notch=(1.-abs(2*u-1.))*18
                z=1090-(108-7*u+2*sign)*t+notch*t**3
                y=-135+12*t-.12*abs(x)+2.8*sign*sin(t*pi)
                y+=3.8*sin(u*2*pi+.7*t)*(.94-.43*t)+(.95 if back else -.95)
                verts.append((x,y,z))
    for i in range(nt):
        for j in range(row):
            j1=(j+1)%row;a=i*row;b=a+row
            f=(a+j,b+j,b+j1,a+j1)
            faces.append(f if sign>0 else f[::-1])
            mids.append(1 if j>=nu else 2 if j in (1,2) and i<11 else 3 if j in (0,9) else 0)
    for top,k in ((False,0),(True,nt*row)):
        for i in range(nu):
            f=(k+i,k+i+1,k+row-2-i,k+row-1-i)
            faces.append(f[::-1] if top==(sign>0) else f)
            mids.append(1)
    mesh('Shawl_Ribbon.'+('L' if sign>0 else 'R'),verts,faces,colors,mids=mids)


def _clasp():
    colors=[mat('Shawl · Clasp outer','#AB6831',.77,.8),
            mat('Shawl · Clasp gold','#F5BE6C',.72,.7),
            mat('Shawl · Clasp highlight','#FFE09A',.62,.55),
            mat('Shawl · Clasp inner','#93491F',.80,.6),
            mat('Shawl · Clasp dome','#F5B956',.71,.65)]
    # Revolve around the fore-aft axis. A boxed rim surrounds a convex centre.
    profile=[(18,-123,0),(20.35,-124,0),(21,-130,0),(21,-135,0),(20.4,-136,1),
             (19,-137.9,1),(17.6,-138.35,2),(16.1,-138.6,1),
             (15.5,-138.25,3),(14.95,-137.8,3),(14.6,-139.6,0),
             (14.1,-141,1),(12.6,-142.8,1),(10.4,-144.4,4),
             (7.3,-145.8,4),(4,-146.5,4),(1.7,-146.78,4)]
    sides=40
    verts,faces,mids=[],[],[]
    for i,(r,y,_) in enumerate(profile):
        for j in range(sides):
            phi=j*2*pi/sides
            verts.append((r*cos(phi),y-5,1100+r*sin(phi)))
            if not i:continue
            k=(i-1)*sides
            l=(j+1)%sides
            faces.append((k+j,k+l,k+l+sides,k+j+sides))
            mids.append(profile[i][2])
    faces.append(tuple(reversed(range(sides))));mids.append(0)
    faces.append(tuple(range(len(verts)-sides,len(verts))));mids.append(4)
    mesh('Shawl_Clasp',verts,faces,colors,mids=mids)
    # A shallow enamel highlight is fitted to the dome's revolved profile.
    def dome(x,z):
        r=sqrt(x*x+z*z)
        for (r0,y0,_),(r1,y1,_) in zip(profile[11:],profile[12:]):
            if r1<=r<=r0:return y0+(r-r0)*(y1-y0)/(r1-r0)
        return -146.8
    for name,x0,z0,w,h in [('Glint',-1.1,6.6,6.1,4.4),('Spark',6.7,4.2,1.6,1.2)]:
        verts,faces=[],[]
        for back in (False,True):
            for j in range(20):
                phi=j*pi/10
                x=x0+w*cos(phi);z=z0+h*sin(phi)+.1*(x-x0)
                verts.append((x,dome(x,z)-5+(1.45 if back else -.4),1100+z))
            verts.append((x0,dome(x0,z0)-5+(1.5 if back else -.62),1100+z0))
        for j in range(20):
            k=(j+1)%20
            faces.extend([(20,j,k),(41,k+21,j+21),(j,j+21,k+21,k)])
        mesh('Shawl_Clasp'+name,verts,faces,mat('Shawl · Clasp shine','#FFF1B6',.03,0))


def build():
    _cloak()
    _braid()
    for s in (-1,1):
        _ribbon(s)
    _clasp()
