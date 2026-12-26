"""Stage 1C statics. Dimensions in mm, X mirrored for character right, -Y forward.
The hand joins the forearm, all five fingers and the glove through a single skin.
No geometry or image data are read from the original assets when this runs.
"""
from math import sin, cos, pi, sqrt, radians, exp
from common import mat, mesh

def _sat(v): return max(0., min(1., v))

def _smooth(u):
    t = _sat(u)
    return (3.-2.*t)*t*t

def _lerp(a,b,t): return a+(b-a)*t

def _profile(keys,z):
    for k in range(len(keys)-1):
        a,b=keys[k],keys[k+1]
        if z<=b[0]:
            f=_sat((z-a[0])/(b[0]-a[0]))
            return tuple(_lerp(u,v,f) for u,v in zip(a[1:],b[1:]))
    return keys[-1][1:]

class _Surface:
    def __init__(self, sign):
        self.sign=sign
        self.v=[]; self.f=[]; self.m=[]

    def point(self,x,y,z):
        self.v.append((x*self.sign,y,z))
        return len(self.v)-1

    def face(self,f,m=0):
        self.f.append(f if self.sign>0 else f[::-1])
        self.m.append(m)

    def bridge(self,a,b,m=0):
        assert len(a)==len(b)
        for j in range(len(a)):
            self.face((a[j-1],b[j-1],b[j],a[j]),m)

    def cap(self,row,m=0):
        # Order the rim so its normal points outward from the capped end.
        n=len(row)
        v=[self.v[i] for i in row]
        p=[sum(a)/n for a in zip(*v)]
        p[0]*=self.sign
        center=self.point(*p)
        for j in range(n):
            self.face((center,row[j-1],row[j]),m)

    def emit(self,name,colors):
        # Discard unused control points inside the thumb opening.
        used=sorted({v for f in self.f for v in f})
        idx={v:k for k,v in enumerate(used)}
        return mesh(name,[self.v[v] for v in used],[[idx[v] for v in f] for f in self.f],
                    colors,smooth=True,mids=self.m)

def _neck():
    # z, half width, throat Y, nape Y. Width at the exposed neck is ~0.64
    # of the eye spacing. Shape the throat separately from the back sweep.
    profile=[(1155,56,  -44,  50), (1176,42,  -39,  43),
             (1194,33.1,-35.4,38), (1206,30.1,-33.7,36.6),
             (1215,28.9,-32.3,36.2),(1223,28.3,-31.7,36.4),
             (1230,28.1,-31.3,36.8),(1236,28.1,-31.6,37.1),
             (1242,28.3,-32.9,37.5),(1247,28.6,-35.2,37.9),
             (1250,28.9,-37.3,38.2),(1254,29.5,-40.8,38.7),
             (1262,31.1,-46.2,39.7),(1276,34.7,-45.5,41.8),
             (1298,39,  -39,  45), (1320,41,  -28,  48)]
    colors=[mat('S1_Neck_Warm','#F2BDAB',.51,.72)]
    S=_Surface(1)
    prev=None
    for z,rx,fr,bk in profile:
        y=.5*(fr+bk);ry=.5*(bk-fr)
        row=[]
        for i in range(32):
            a=2*pi*i/32
            row.append(S.point(rx*cos(a),y+ry*sin(a),z))
        if prev is None:S.cap(row[::-1])
        else:S.bridge(row,prev)
        prev=row
    S.cap(prev)
    return S.emit('01_Neck',colors)

def _arm(sign):
    # K = across the palm, starting at the index side. N = dorsal. P = distal.
    # Handedness is applied once after building the anatomical left side.
    colors=[
        mat('S1_ArmSkin','#FCEEE2',.63,.85),
        mat('S1_Fingerless_Glove','#534C64',.72,.92),
        mat('S1_Glove_Piping','#3F384F',.66,.60),
        mat('S1_Glove_Bind','#635C73',.69,.78),
        mat('S1_Fingertips','#FCE6D9',.54,.65),
        mat('S1_Glove_Recess','#FBE2D2',.61,.72),
        mat('S1_Glove_Rib','#494356',.64,.83),
        mat('S1_Glove_Edge','#382F46',.45,.55),
        mat('S1_Nail','#F9DFD4',.42,.38),
    ]
    S=_Surface(sign)
    # Longitudinal tilt relative to negative Z, dorsal angle relative to outer side.
    tilt=radians(34.)
    twist=radians(42.)
    def place(x,y,z,alpha,q,d,tw=twist):
        u=q*sin(tw)+d*cos(tw)
        return S.point(x+cos(alpha)*u,y+q*cos(tw)-d*sin(tw),z+sin(alpha)*u)
    def hand(q,d,p,forward=0.):
        # Keep the cuff aligned to the sleeve while allowing the fingers to
        # reach the lateral contour of the approved A-pose.
        alpha=tilt+radians(8.8)*_smooth((p-4.)/50.)
        return place(290.1+p*sin(alpha),-forward,777.-p*cos(alpha),alpha,q,d)
    # Ring winding is clockwise viewed from the fingertips. Midpoint edge points
    # are shared by the four finger sockets to keep their webbing manifold.
    def ring(fn):
        return ([fn(i,1) for i in range(17)]+[fn(16,0)]+
                [fn(i,-1) for i in range(16,-1,-1)]+[fn(0,0)])
    arm=[
        # x,y,z,angle, radii, band material to previous loop.
        (102,0,1168,19,9,10,0),
        (106,0,1160,20,17,18,0),
        (110.6,0,1150.7,21.5,23,24,0),
        (120,0,1127,22,25,27.3,0),
        (137,0,1085,22,26.4,27,0),
        (147,1,1060,22,25.5,26.5,0),
        (162,1,1023,22,24.5,25,0),
        (176,2,991,23,22.8,23,0),
        (181.1,1,977.4,24,22.6,22.3,0),
        (184.4,0,968.8,25,22.7,22,0),
        (190,0,957.5,27,23.7,22.3,0),
        (201,0,936,29,25.3,23.8,0),
        (216,0,910,29,25.8,23.7,0),
        (233,0,880,29.2,24,22.5,0),
        (255,0,840,29,20.6,19,0),
        (265.9,0,820.6,29,19.1,16.8,0),
        (267.8,0,817.5,29,18.9,16.6,0),
        (268.4,0,816.4,29,18.8,16.6,0),
        (268.7,0,815.9,29,20.4,17.8,2),
        (269.2,0,815.0,29,21.9,19.1,3),
        (270.1,0,813.2,29,22.3,19.7,3),
        (271.1,0,811.4,29,22.2,19.6,1),
        (288.9,0,779.6,32,21.1,18.5,6),
        (289.4,0,778.5,33,21.3,18.9,2),
        (290.1,0,777.,34,21.4,19.1,3),
        (291.0,0,775.6,34,21.2,18.5,1),
        (291.6,0,774.6,34,19.7,16.6,2),
    ]
    previous=None
    for j,(x,y,z,ang,a,b,m) in enumerate(arm):
        def armv(i,side):
            t=(i-8)/9*pi*.5
            q,d=(a*sin(t),b*cos(t)*side) if side else (a*(1 if i else -1),0)
            if j in (21,22) and i%2==1: q*=.977;d*=.975
            return place(x,y,z,radians(ang),q,d)
        this=ring(armv)
        if previous is None:S.cap(this)
        elif m==6:
            for i in range(len(this)):
                S.face((previous[i-1],this[i-1],this[i],previous[i]),1 if i%2 else 6)
        else:S.bridge(previous,this,m)
        previous=this
    # A real shallow, bevelled opening on the back of the glove. Thin strips of
    # textile occupy the walls from the outer surface to the exposed hand.
    palm=[
        # distal position, half width, half depth
        (4,20,15.6),(7,20.7,15.),(10.5,21.4,14.6),(12,22.2,14.5),
        (13.2,22.7,14.6),(15,23.7,14.8),(18,24.9,14.7),(26,27.1,14.5),
        (34,28.3,13.8),(40,28.9,13.0),(41.5,29.0,12.9),(43,29.1,12.85),
        (46,29.4,12.5),(51,29.9,11.9),(57,30,10.4),(62,29.6,9.2)
    ]
    palm_rows=[]
    # Back of glove panel spans columns 4..12. Finger roots return to even
    # spacing; the skin patch is recessed through a rounded lip.
    us=[-1,-.93,-.81,-.626,-.567,-.506,-.33,-.165,0,.165,.33,.506,.567,.626,.81,.93,1]
    for j,(p,w,b) in enumerate(palm):
        def vertex(i,side):
            u=(i-8)/8
            f=_smooth((p-44)/18)
            t=_lerp(us[i],u,f)
            ease=1.-_smooth((p-4)/13)
            if side:t=_lerp(t,sin(u*pi*.5*8/9),ease)
            q=w*t
            shape=_lerp(sqrt(max(0,1.-.83*t**4)),sqrt(max(0,1.-t*t)),ease)
            if side==0:shape=0
            d=b*shape*side
            d-=(3.2*t*t+1.2*t)*_smooth((p-6)/38)
            if i in (4,12) and side==1 and j in (4,10):q*=.96
            if side==1 and 4<=i<=12 and 4<=j<=10:d-=1.35
            if side==1 and i in (5,11) and j in (4,10):q*=.98
            knuckle=(2.6-6.7*t*t-2.6*t)*_smooth((p-29)/33)
            return hand(q,d,p+knuckle)
        row=ring(vertex)
        # rows 5..9 and the palmar outer quarter leave a socket for the thumb.
        for a in range(36):
            b1=(a+1)%36
            if 6<=j<=9 and 32<=a<=35: continue
            m=1
            if 4<=a<12 and 5<=j<=10:m=5
            elif ((a in (3,12) and 4<=j<=11) or (j in (4,11) and 4<=a<12)):m=7
            if j==0:m=2
            S.face((previous[a],row[a],row[b1],previous[b1]),m)
        palm_rows.append(row)
        previous=row
    # Closed thumb web. Thumb tube uses the open patch boundary as its first
    # ring, instead of sinking a disjoint finger primitive into the glove.
    thumbbase=(palm_rows[5][32:]+[palm_rows[5][0]]+
               [palm_rows[r][0] for r in range(6,10)]+palm_rows[9][32:][::-1]+
               [palm_rows[r][32] for r in range(8,5,-1)])
    assert len(thumbbase)==16
    thumb=[
        # q,d,p,flex angle measured from palm plane normal to ulnar side, r, thickness, mat
        (-34.2,-8.8,29.5,29,10.5,8.,1),(-36.4,-10.2,34,39,9.95,8.05,1),
        (-38.4,-11.4,38,50,9.35,7.9,1),(-40.7,-12.5,43,58,8.7,7.65,1),
        (-41.2,-12.8,44.1,59,8.8,7.75,3),(-41.65,-13.1,45.0,60,7.8,6.7,2),
        (-42.3,-13.5,47.2,61,7.,6.3,0),(-45.5,-14.3,54.1,66,6.4,6.,0),
        (-46.5,-14.6,56.5,70,6.58,6.,0),(-47.1,-14.9,59.3,79,6.1,5.76,0),
        (-47.3,-15.2,61.5,82,5.83,5.54,0),
        (-47.4,-15.5,64.,86,5.6,5.25,0),(-47.2,-16.1,67.,92,5.2,4.7,0),
        (-46.9,-17.,69.3,96,4.3,4.,0),(-46.7,-17.6,70.7,98,3.55,3.14,0),
        (-46.5,-17.8,71.4,99,2.6,2.3,4),
        (-46.2,-18.1,72.,100,1.05,.92,4)
    ]
    prev=thumbbase
    for q,d,p,ang,r,b,m in thumb:
        a=radians(ang)
        row=[]
        for i in range(16):
            inset=0.
            # Round both corners of the nail bed on the same skin surface.
            if p==61.5 and 3<=i<=6:inset=.35*(4.5-i)
            arc=.93 if p==61.5 and i in (3,6) else 0.
            theta=-pi*(.75+(i+inset)/8)
            row.append(hand(q+r*sin(a)*cos(theta),d+b*sin(theta),p+arc+r*cos(a)*cos(theta),
                            13.*_smooth((p-27.)/43.)))
        S.bridge(prev,row,m)
        if 64.<=p<=70.7:
            # The thumb nail faces diagonally toward the index side.
            for j in (4,5,6): S.m[-16+j]=8
        prev=row
    S.cap(prev[::-1],4)
    # Four digital roots share a single topological ring with metacarpal arches.
    # Radius, separate knuckles, distal curl and the shorter little finger govern
    # the gaps in the open-hand silhouette.
    mid=[previous[35]]+[hand(v, -3.2*(v/29.6)**2-1.2*(v/29.6),
                             62+2.6-6.7*(v/29.6)**2-2.6*v/29.6)
                       for v in (-14.8,0.,14.8)]+[previous[17]]
    # q centre, transverse splay, length, curl depth, finger radius.
    digits=[(-22.2,-11.,49.5,8.9,6.65),(-7.4,-2.3,61,15.8,6.95),
            (7.4,6.,55,15.5,6.5),(22.2,14.9,47,8.,5.55)]
    levels=[
        # fractional arc length, radius ratio, dorsal thickness ratio, incoming material
        (.049,1.047,1.075,1),(.14,1.035,1.03,1),(.22,1.04,1.04,1),
        (.251,1.04,1.04,3),(.265,.92,.91,2),(.31,.86,.85,0),
        (.40,.828,.801,0),(.465,.863,.835,0),(.505,.837,.83,0),
        (.66,.713,.70,0),(.716,.752,.76,0),(.761,.708,.702,0),
        (.8,.685,.694,0),(.85,.673,.689,0),(.91,.622,.61,0),(.963,.457,.452,0),
        (.993,.223,.20,4),(1.,.11,.10,4)]
    for k,(center,splay,length,curl,r) in enumerate(digits):
        a=k*4
        prev=(previous[a:a+5]+[mid[k+1]]+
              [previous[34-i] for i in range(a+4,a-1,-1)]+[mid[k]])
        t=center/29.6
        p0=62+2.6-6.7*t*t-2.6*t
        d0=-3.2*t*t-1.2*t
        for f,rr,bb,m in levels:
            u=center+splay*(f*1.2-.2*f*f)
            d=d0-curl*(.13*f+.63*_smooth((f-.30)/.84)+.24*_smooth((f-.69)/.38))
            p=p0+length*f
            row=[]
            for i in range(12):
                inset=0.
                if i in (1,3):
                    if f==.8:inset=.28*(2-i)
                    elif f in (.85,.91):inset=.2*(i-2)
                theta=pi*(5-i-inset)/6
                dx=r*rr*cos(theta)
                dy=r*bb*sin(theta)
                dz=(-dx*splay*(1.2-.4*f)+dy*curl*2*f)/length
                if i in (1,3) and f==.8:dz+=.96
                row.append(hand(u+dx,d+dy,p+dz))
            S.bridge(prev,row,m)
            if .81<f<.97:
                for j in (2,3): S.m[-12+j]=8
            prev=row
        S.cap(prev[::-1],4)
    obj=S.emit('06_Arm_Glove.'+('L' if sign==1 else 'R'),colors)
    obj['topology_note']='One connected manifold. Dorsal cloth inset, four shared finger webs and thumb saddle.'
    return obj

# z, |x|, y, transverse and sagittal radii. Shape is deliberately asymmetric
# between the calf front, rear belly, and kneecap.
_LEG=[
    (293,90.,0.,37.,41.),(310,90.,0.,37.8,42.4),(345,90.,0.,38.6,43.),
    (356,89.,-1.,39.,43.5),(371,87.3,-3.,39.8,44.1),
    (386,84.9,-6.5,40.,44.4),(404,81.2,-13.,39.,43.),
    (425,77.8,-20.,36.6,40.2),(439,76.6,-25.,35.0,38.9),
    (452,76.,-29.,34.3,39.7),(465,75.5,-30.,34.6,41.),
    (479,75.3,-29.,35.1,42.3),(497,75.,-26.,37.2,44.8),
    (520,75.,-22.,40.8,48.3),(548,74.4,-18.,45.3,52.),
    (582,74.,-14.,50.6,55.9),(609,73.8,-12.,53.2,58.),
    (631,73.,-9.,54.5,59.),(660,71.8,-6.,55.5,60.3),
    (685,71.,-3.,56.,61.),(708,70.5,-1.,56.1,61.),
    (735,70.,0.,55.7,60.3),(750,70.,0.,55.,60.)]

def _leg(sign):
    bandage=sign<0
    S=_Surface(sign)
    colors=[
        mat('S1_LegSkin','#FCEEE2',.66,.86),
        mat('S1_Skirt_Shade','#EFBFAE',.65,.85),
        mat('S1_Interlining_Shade','#E4AA9B',.48,.76),
    ]
    if bandage:
        colors+= [mat('S1_Wrap_01','#F8F5F6',.68,.8),
                  mat('S1_Wrap_02','#F1EEF1',.68,.79),
                  mat('S1_Wrap_turn','#E4DDE6',.56,.74),
                  mat('S1_Wrap_Seam','#918590',.52,.52)]
    else:
        colors+= [mat('S1_Stocking','#5E4E5D',.82,.87),
                  mat('S1_Stocking_Welt','#635365',.79,.80),
                  mat('S1_Stocking_Rim','#766377',.65,.71),
                  mat('S1_Stocking_Seam','#453948',.54,.67)]
    def coords(z,a,r):
        x,y,rx,ry=_profile(_LEG,z)
        lateral,depth=cos(a),sin(a)
        # Slight tibial crest, knee pad and inner calf. No sculpture overlays.
        knee=exp(-((z-466)/18.)**2)
        inner=exp(-((z-391)/34.)**2)
        x+=lateral*(rx+r+(.6-1.05*lateral)*inner)
        y+=depth*(ry+r)
        if depth<0:
            y-=4.*knee*(-depth)**4
        else:y-=1.25*knee*depth**4
        return x,y,z
    # z near side, roll slope, projected centre droop, curl from front to back
    # and extra roll radius. Consecutive rows form an actual fabric turn.
    rings=[]
    def add(z,mat,r=0,slope=0,droop=0,curl=0):
        rings.append((z,slope,droop,curl,r,mat))
    for z in [750,735,710,690,682]:add(z,2)
    add(674,1,0,-2,1,3);add(666,1,0,-4,3,5);add(631,0)
    # Upper binding and soft compression of the visible skin at the rim.
    def hem(z,mat,r=0):
        add(z,mat,r,-3.1,2.4,-1.7)
    hem(616,0,-.04);hem(612.6,0,-.40);hem(612.1,6,.74);hem(611.2,5,1.34)
    hem(609.75,3 if bandage else 4,1.53)
    if bandage:
        # One closed leg mesh, with raised diagonal edges alternating across it.
        strips=[
            (576.,-3.8,4.5,-1.,[594.],3),
            (558.,7.4,3.,-3.,[],4),
            (511.,-2.,7.,-3.,[541.,524.],3),
            (439.,8.2,6.,2.,[487.,477.,465.,454.],4),
            (402.,10.,4.1,-1.,[421.],3),
            (369.,-4.3,4.2,-1.,[386.],4),
            (354.,4.6,2.3,1.2,[],3)]
        preceding=(610.,-3.1,2.4,-1.7)
        for z,tilt,dr,cr,interior,mi in strips:
            for h in interior:
                t=(preceding[0]-h)/(preceding[0]-z)
                add(h,mi,.58,_lerp(preceding[1],tilt,t),_lerp(preceding[2],dr,t),_lerp(preceding[3],cr,t))
            for off,rad,mc in [(2.6,1.07,mi),(1.25,1.53,mi),(.42,1.54,5),(-.25,.49,6),(-.97,.34,6),(-1.90,.45,5)]:
                add(z+off,mc,rad,tilt,dr,cr)
            preceding=(z,tilt,dr,cr)
    else:
        hem(601.,4,.78);hem(597.,4,.44)
        for z in [590,578,561,546,531,514,500,490,480,471,462,453,442,428,414,400,386,376,366,356]:
            add(z,3,.36)
    for z in [343,336,321,310,299,293]:add(z,3,.14 if z>299 else -.76)
    previous=None
    for z,slope,drop,curl,r,mi in rings:
        row=[]
        for i in range(36):
            a=i*2*pi/36.
            h=z+slope*cos(a)-drop*sin(a)**2+curl*sin(a)
            row.append(S.point(*coords(h,a,r)))
        if previous is None:S.cap(row,mi)
        else:S.bridge(previous,row,mi)
        previous=row
    S.cap(previous[::-1],3)
    return S.emit('06_Leg_Wrapped.R' if bandage else '06_Leg_Stocking.L',colors)

def build():
    _neck()
    for sign in (-1,1):
        _arm(sign)
        _leg(sign)
