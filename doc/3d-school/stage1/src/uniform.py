"""School uniform. Body-facing parts modelled as closed garments, in millimetres."""
from math import pi, sin, cos, sqrt, exp
from mathutils import Vector
from common import mesh, mat, ball, tube

TAU = 2*pi


def _ground(v):
    return max(0., min(1., v))


def _palette():
    swatches = {
        'blouse': ('FDC6CC', .82), 'rose': ('F1AFBD', .87),
        'collar': ('FFD6D8', .85), 'foldlight': ('FFD0D2', .78),
        'fold': ('D78D9E', .83), 'gather': ('B58596', .75),
        'inside': ('A16979', .83), 'lining': ('845361', .78),
        'hem': ('75514C', .88), 'hem_recess': ('56353D', .91),
        'edge': ('6B4147', .6), 'piping': ('AF6A77', .59),
        'tie': ('BB3133', .85), 'stripe': ('E58465', .86),
        'tie_edge': ('862333', .8), 'tie_dimple': ('9F2D36', .8),
        'leather': ('78584D', .91), 'loop': ('8C6657', .85),
        'bead': ('A47B64', .82), 'rim': ('54383A', .76),
        'leather_side': ('674742', .83), 'silver': ('C6BCC5', .7),
        'pewter': ('8F8191', .73), 'shine': ('F3E8E0', .53),
    }
    return {key:mat('Uniform / '+key, color, shade, .85)
            for key,(color,shade) in swatches.items()}


def _finish(name,verts,faces,mats,mids,smooth=True):
    # All connected shells are watertight. Preserve outward normals for both
    # left and right copies without negative scale or destructive modifiers.
    pts = list(map(Vector,verts))
    vol = sum(pts[f[0]].dot(pts[f[i]].cross(pts[f[i+1]]))
              for f in faces for i in range(1,len(f)-1))
    if vol < 0:
        faces=[tuple(reversed(v)) for v in faces]
    return mesh('Uniform / '+name,verts,faces,mats,smooth=smooth,mids=mids)


def _loft(name,rings,materials,m_id=lambda row,col:0,wrap=False,cap=0,smooth=True):
    n=len(rings[0])
    assert all(len(row)==n for row in rings)
    verts=[p for ring in rings for p in ring]
    faces=[];mids=[]
    for row in range(len(rings)-(0 if wrap else 1)):
        start=row*n; end=(start+n)%len(verts)
        for j in range(n):
            nxt=(j+1)%n
            shade=m_id(row,j)
            a,b,c,d=start+j,start+nxt,end+nxt,end+j
            if isinstance(shade,tuple):
                # Turn an occasional cloth dart into a tapered colour boundary.
                faces.extend([(a,b,c),(a,c,d)] if shade[0] else [(a,b,d),(b,c,d)])
                mids.extend((0,shade[1]))
            else:
                faces.append((a,b,c,d))
                mids.append(shade)
    if not wrap:
        for ring,up in ((0,-1),(len(rings)-1,1)):
            p=Vector((0,0,0))
            for v in rings[ring]:p+=Vector(v)
            centre=len(verts)
            verts.append(p/n)
            for j in range(n):
                faces.append((centre,ring*n+j,ring*n+(j+up)%n))
                mids.append(cap)
    return _finish(name,verts,faces,materials,mids,smooth)


def _rounds(N):
    return [TAU*j/N for j in range(N)]


def _thicken(name,xy,faces,mats,mids,thickness):
    # Extrude a whole open panel including all its rim edges.
    n=len(xy)
    verts=[*xy,*[(x,y+thickness,z) for x,y,z in xy]]
    border={}
    for f in faces:
        for j,v in enumerate(f):
            w=f[(j+1)%len(f)]
            if (w,v) in border:del border[(w,v)]
            else:border[(v,w)]=1
    fs=[*faces,*[tuple(v+n for v in reversed(f)) for f in faces]]
    fs.extend((w,v,v+n,w+n) for v,w in border)
    return _finish(name,verts,fs,mats,[*mids,*([len(mats)-1]*(len(fs)-len(faces)))])


def _seam(name,pts,r,material,closed=False):
    return tube('Uniform / '+name,pts,r,material,sides=5,closed=closed)


def _blouse(m):
    # z, half-width, front depth, back depth, belt tilt amount, fold gain
    profile=[
        (1206,42,40,39,0,0),(1201,53,51,49,0,0),
        (1194,70,60,57,0,.12),(1184,99,68,61,0,.16),
        (1177,106,72,64,0,.2),(1167,110,75,68,0,.26),
        (1150,112,80,72,0,.40),(1120,112,93,77,0,.52),
        (1100,111,100,80,0,.39),(1074,111,105,81,0,.25),
        (1052,108,105,80,0,.18),(1027,104,101,78,0,.15),
        (1000,100,96,77,0,.46),(970,96,92,75,0,.54),
        (950,96,89,75,.08,.61),(933,97,88,76,.31,.81),
        (920,102,88,78,.57,1.1),(906,109,92,82,.89,1.04),
        (897,113,92,83,1,.57),(886,113,92,82,1,.26),
        (874,109,88,79,1,.12)]
    rings=[]
    for z,rx,fr,bk,tilt,gain in profile:
        row=[]
        for a in _rounds(64):
            # Woven cotton gathers toward the belt, not rigid radial grooves.
            x=sin(a);c=cos(a)
            t=(z-900)/300
            q=cos(a*11-t*6.7)*.78+sin(7*a+t*7)*.75+cos(16*a+t*5)*.6
            q-=3.25*exp(-((abs(x)-.54-.21*t)/.063)**2)
            q*=gain
            yc=.5*(bk-fr)-(.5*(bk+fr)+q)*c
            row.append(((rx+q)*x,yc,z-19.1*tilt*x+gain*sin(7*a)*1.42))
        rings.append(row)
    def torso_shade(i,j):
        if i>=17:return 1
        if i==16 and j in (4,12,20,36,45,53,60):return (j in (4,20,53),1)
        return 0
    _loft('Shirt bodice',rings,[m['blouse'],m['rose']],torso_shade)
    # Short sleeves sit inside the detachable bell sleeves. Each hem is
    # returned into a recessed inner wall and not a single-sided cutout.
    for s,side in [(-1,'R'),(1,'L')]:
        def ring(cx,cz,rx,ry,tilt):
            row=[]
            for a in _rounds(32):
                u=sin(a);c=cos(a)
                crinkle=(.61*sin(4*a+.5)+.26*sin(7*a))*max(0,min(1,(1130-cz)/72))
                q=_ground((1134-cz)/53)
                taper=3.55*q*q*(3-2*q)*max(0,u)**1.5
                row.append((s*(cx+(rx+crinkle)*u-taper),-(ry+crinkle)*c,cz+u*tilt))
            return row
        shape=[
          (96,1183,11,13,0),(105,1181,19,24,0),(111,1176,24,31,1),
          (113,1165,28,35,3),(116,1150,30,37,5),
          (122,1131,32,39,8),(133,1100,33,39,11),
          (145,1067,34,39,13),(146,1064,34,39,13),
          (146.4,1063,34,39,13),(150.4,1053,34.5,40,13),
          (151.3,1050,34.5,40,13),(151.6,1049,34,39.5,13),
          (151.5,1049,31,36.5,12),(149,1055,31,36,12),
          (142,1073,30,34,12),(126,1112,28,32,8),(109,1157,10,17,1)]
        rings=[ring(*p) for p in shape]
        _loft('Short sleeve.'+side,rings,[m['blouse'],m['rose'],m['inside'],m['piping']],
              lambda i,j:0 if i<8 else 3 if i in (8,12) else 1 if i<12 else 2)
        _seam('Armhole welt.'+side,ring(151.4,1049.2,34.2,39.6,12.8),.75,m['piping'],True)


def _collar(m):
    # Fit the inside of the stand to the throat and a higher nape, then
    # return its lower edge into the shoulder before the two lapels flare.
    rings=[]
    # half width, front/back radii and elevations at front, side, back
    profile=[(32.2,38,40.6,1208,1219,1234),(35.7,41,43.6,1207,1218,1233),
             (39.1,45,46.2,1204,1214,1228),(51.2,57,54.6,1190,1201,1209),
             (60.4,66,59.3,1179,1193,1199),(61.1,67,60,1177,1191,1197),
             (60.7,66.7,59.5,1176,1190,1196),(51,54,52,1176,1188,1193),
             (34.6,38.6,38.6,1177,1188,1191),(30.6,36.9,39.2,1206,1217,1232)]
    for rx,fr,bk,zf,zs,zb in profile:
        ring=[]
        for a in _rounds(48):
            u=cos(a)
            ring.append((rx*sin(a),.5*((1-u)*bk-(1+u)*fr),
                         zs+.5*(zf-zb)*u+(.5*(zf+zb)-zs)*u*u))
        rings.append(ring)
    _loft('Collar stand',rings,[m['blouse'],m['collar'],m['fold']],
          lambda i,j:1 if i<6 else 2 if i==6 else 0,wrap=True)
    for side,sign in [('L',1),('R',-1)]:
        # Turn the first rib into the stand, then flare out to the point.
        ribs=[((4,-41,1207),(33,-19,1211)),
              ((7,-55,1198),(45,-29,1206)),
              ((12,-70,1187),(61,-49,1198)),
              ((18,-78,1174),(58,-64,1186)),
              ((25,-84,1159),(50,-76,1167)),
              ((33,-88,1142),(36,-88,1142))]
        verts=[]
        for a,b in ribs:
            for j in range(7):
                u=j/6
                x,y,z=Vector(a).lerp(Vector(b),u)
                verts.append((sign*x,y-2.8*sin(u*pi),z+1.5*sin(pi*u)))
        faces=[(i,i+1,i+8,i+7) for i in range(len(verts)-7) if i%7!=6]
        _thicken('Lapel.'+side,verts,faces,[m['collar'],m['fold']],[0]*len(faces),3.3)
        pts=[verts[j*7] for j in range(len(ribs))]+[verts[j*7+6] for j in reversed(range(len(ribs)))]
        _seam('Lapel stitch.'+side,pts,[.24,.52,.78,.92,1,1.12,1.12,1,.9,.76,.52,.18],m['piping'])


def _tie(m):
    # Diagonal stripes are cut into the same surface. Vertex sharing across
    # the colour boundaries avoids coplanar overlays or floating decals.
    def point(x,z):
        # Centreline of the hanging front edge, in side profile.
        anchors=[(916,95),(940,97),(970,101),(1000,105),(1030,110),
                 (1050,113),(1075,113),(1100,109),(1120,102),(1151,88)]
        for (a,da),(b,db) in zip(anchors,anchors[1:]):
            if z<=b+.0001:
                depth=da+(z-a)/(b-a)*(db-da)
                break
        else:depth=89
        return (x,-depth-1.8+.0037*x*x+exp(-((z-1140)/22)**2)*1.25*cos(.4*x),z)
    def width(z):
        return 27.4*(z-917)/28 if z<945 else 27.4-15.5*(z-945)/206
    def intersect(poly,level,above):
        ans=[]
        def distance(p):return (p[1]-.68*p[0]-level)*(1 if above else -1)
        for a,b in zip(poly,poly[1:]+poly[:1]):
            da,db=distance(a),distance(b)
            if da>=-1e-7:ans.append(a)
            if da*db<0:
                u=da/(da-db)
                ans.append(tuple(v+u*(w-v) for v,w in zip(a,b)))
        return ans
    verts=[];faces=[];mids=[];index={}
    def vid(p):
        key=tuple(round(v,5) for v in p)
        if key not in index:
            index[key]=len(verts);verts.append(point(*p))
        return index[key]
    zs=[917,929,942,945,956,970,987,1000,1016,1030,1043,1050,1062,1075,1088,1100,1111,1120,1130,1141,1151]
    bands=[-1,-.75,-.5,-.25,0,.25,.5,.75,1]
    for a,b in zip(zs,zs[1:]):
        for l,r in zip(bands,bands[1:]):
            panel=[(width(a)*l,a),(width(a)*r,a),(width(b)*r,b),(width(b)*l,b)]
            for k in range(11):
                z=889+28*k
                p=intersect(intersect(panel,z,True),z+28,False)
                face=tuple(dict.fromkeys(vid(v) for v in p))
                if len(face)>2:faces.append(face);mids.append(int(k%2==1))
    _thicken('Diagonal necktie',verts,faces,[m['tie'],m['stripe'],m['tie_edge']],mids,3.6)
    for s,side in [(-1,'R'),(1,'L')]:
        _seam('Tie edging.'+side,[point(s*width(z),z) for z in zs],.91,m['tie_edge'])
    # Rounded five-sided knot, slightly dimpled at its tuck.
    sections=[(1189,14,66,6,.0),(1187,18.5,70,9.8,.0),(1182,20.8,74,10.6,.05),
              (1175,20,78,10.7,.20),(1170,19,80,11,.28),(1158,15,84,11,.31),
              (1154,14.6,85,10.8,.22),(1146,13.4,86,9.8,0),(1143,12,86,8,0)]
    rings=[[(sin(a)*rx,-d-ry*cos(a),z+sin(a)*rx*tilt) for a in _rounds(28)]
           for z,rx,d,ry,tilt in sections]
    _loft('Tie knot',rings,[m['tie'],m['stripe'],m['tie_dimple']],
          lambda i,j:1 if i in (4,5) else 2 if i in (0,7) else 0)


def _belt(m):
    # The front and rear fall naturally toward the character's left hip.
    angle=-.18
    def band(a,rad,dz):
        # Roll the top edge inward at the hips, clear of the coat seam.
        inset=1.9*_ground((dz+3)/20)*sin(a)**4
        x=(118+rad-inset)*sin(a)
        return (x,-5-(91+rad)*cos(a),875+angle*x+dz)
    profile=[(-10,18),(-3,20),(0,20),(1.1,19),(1.5,17),(1.5,-17),
             (1.1,-19),(0,-20),(-3,-20),(-8,-18),(-9,-12),(-10,12)]
    _loft('Angled leather belt',[[band(a,r,h) for a in _rounds(64)] for r,h in profile],
          [m['leather'],m['bead'],m['rim'],m['leather_side']],
          lambda i,j:0 if i==4 else 1 if i in (2,3) else 2 if i in (5,6) else 3,wrap=True)
    # Curved rectangular tongue, keeper and cast metal buckle.
    def leather(x,z,d=0):
        return (x,-5-(92.5+d)*sqrt(max(0,1-(x/(119.5+d))**2)),875+angle*x+z)
    def tab(name,slices,material,base,height):
        rings=[]
        for x,h in slices:
            rings.append([leather(x,h*v,base+u*height) for u,v in [
                 (0,-.94),(.16,-1),(.81,-1),(1,-.91),(1,.91),(.81,1),(.16,1),(0,.94)]])
        _loft(name,rings,[m[material],m['rim'],m['leather_side']],
              lambda i,j:0 if j==3 else 1 if j in [0,6] else 2,cap=1)
    tab('Belt tip',[(x,18.8) for x in (16,24,32,40,48,56,64,72)]+[(78,18.2),(84,15.8),(89,10),(91,4)],'leather',-.4,3.6)
    tab('Keeper',[(x,21.4) for x in (40,42,45,48,52)],'loop',-1,7)
    def buckle(x,z,d):
        return (x+z*.18,-100.5-d+.002*x*x,875+angle*x+z)
    def rectangular(rx,rz,r,d):
        pts=[]
        for j,(sx,sz) in enumerate(((1,1),(-1,1),(-1,-1),(1,-1))):
            for k in range(5):
                a=pi*.5*(j+k/4)
                pts.append(buckle(sx*(rx-r)+r*cos(a),sz*(rz-r)+r*sin(a),d))
        return pts
    spec=[(35,24,5,-4),(36,25,6,-2),(36,25,6,3.6),(34,23,4,5.6),
          (30,19,2.4,5.9),(28,17,2,4.6),(28,17,2,-2),(29,18,3,-4)]
    _loft('Silver buckle',[rectangular(*r) for r in spec],[m['pewter'],m['silver'],m['shine'],m['rim']],
          lambda i,j: (2 if j<5 or j in range(15,19) else 1) if i==2 else 1 if i==3 else 3 if i in (5,7) else 0,wrap=True)
    _seam('Buckle inner bevel',rectangular(28,17,2,4.5),.61,m['pewter'],True)
    _seam('Buckle pin',[buckle(x,0,d) for x,d in [(-37,4),(-34,6),(-30,7),(-21,7),(-14,5),(-10,2),(-9,-2)]],
          [2.2,3.1,3,2.8,2.6,2.25,1.1],m['silver'])
    for n,x in enumerate((-73,-53,-9,15)):
        ball('Uniform / Pin socket %02d'%n,leather(x,0,.2),(1.8,.75,2.25),m['rim'],10,6)


def _pleats(m,hem):
    # A knife fold doubles back under the previous panel at each ridge. Both
    # sides have explicit turnbacks, so even the narrow folds remain solid.
    # Columns: outside (u, depth), inside (u, depth), hem lift in mm.
    facets=[(.000,.11,-.002,-.05,0),(.016,.02,.000,-.08,.2),
            (-.050,-.54,-.069,-.47,3),(-.079,-.97,-.107,-.95,6),
            (-.059,-1.14,-.072,-1.30,8),(-.004,-1.08,.007,-1.22,9),
            (.046,-.61,.071,-.65,8),(.113,-.27,.126,-.40,6.4),
            (.246,-.08,.251,-.22,4.6),(.51,.01,.51,-.13,3.1),
            (.78,.06,.78,-.08,1.6),(.943,.11,.943,-.04,.4)]
    pleats=14
    def ring(t=None,up=0,inner=False):
        pts=[]
        for j in range(pleats):
            for outer_u,outer_d,inner_u,inner_d,lift in facets:
                u,d=(inner_u,inner_d) if inner else (outer_u,outer_d)
                a=(j+u-.050)*TAU/pleats
                x=sin(a);y=cos(a)
                # Inset the top into the lower edge of the angled belt.
                top=856-20.5*x
                # Keep the back rim above the dipped front at the central fold.
                bot=hem+13*x*x+lift*.91+1.9*sin(3*a)+1.15*sin(6*a)+8.8*max(0,-y)**7
                k=1-up/(top-bot) if t is None else t
                z=top+(bot-top)*k
                k=max(0,k)
                r=(7+8*k)*d
                rx=113+63*k**.92+r
                depth=84+51*k+2.2*k*(1-y)+r
                xx=x*rx
                yy=-y*depth-4*(1-k)
                q=_ground((abs(xx)-45)/79)
                # The front panels flatten toward the coat's opening so the
                # overcoat can fall beside them without inflating the hips.
                yy-=min(0,yy)*.15*q*q*(3-2*q)*k*(2-k)
                pts.append((xx,yy,z))
        return pts
    ts=(-.12,-.02,.06,.14,.25,.42,.58,.69,.765)
    rings=[ring(t=t) for t in ts]
    rings.extend(ring(up=h) for h in (24,22.8,21.4,16,3,1,0))
    outer=len(rings)
    rings.extend(ring(up=h,inner=True) for h in (0,3,22.8))
    rings.extend(ring(t=t,inner=True) for t in reversed(ts))
    def color(i,k):
        p=k%len(facets)
        if i>=outer:return 7
        if i==outer-1 or i==14 or i==10:return 6
        if i>=11:return 5 if p in (1,2,3,4,5,6) else 4
        return 3 if 1<=p<=5 else 2 if p==6 else 1 if p==7 else 0
    _loft('Pleated skirt',rings,[m['blouse'],m['rose'],m['fold'],m['gather'],m['hem'],
         m['hem_recess'],m['edge'],m['inside']],color,wrap=True)
    # Opaque lining bridges the upper legs and closes the underside.
    liner=[(hem+23,139,98),(hem+29,139,98),(hem+54,133,97),(826,96,67),(850,86,61)]
    _loft('Opaque underskirt', [[(sin(a)*rx,-cos(a)*ry-3,z) for a in _rounds(40)]
                                for z,rx,ry in liner],[m['inside'],m['lining']],cap=1)


def build(hem=685):
    m=_palette()
    _blouse(m)
    _collar(m)
    _tie(m)
    _belt(m)
    _pleats(m,float(hem))
