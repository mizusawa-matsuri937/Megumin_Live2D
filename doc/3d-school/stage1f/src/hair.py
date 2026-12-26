"""1F hatless school bob. Closed, separately editable locks authored in mm.
The swept-section tools are adapted from the 1E modelling kit. All profiles,
ear cutouts, crown sections and strand paths target the new skull.
"""
from math import radians, sin, cos, pi, floor, acos
from mathutils import Vector
from common import mat, mesh


def _materials():
    # Soft purple undertone at the roots, warmer sienna in the light.
    return {
        'well': mat('Hair.01 | Underlayers', '#372D39', .53, .66),
        'base': mat('Hair.02 | Cocoa brown', '#51414C', .68, .68),
        'top': mat('Hair.03 | Crown', '#5C4B55', .59, .69),
        'tip': mat('Hair.04 | Mahogany', '#5D4951', .56, .75),
        'dark': mat('Hair.06 | Deep fold', '#463845', .65, .51),
        'light': mat('Hair.07 | Reflection', '#856B77', .28, 0),
        'glint': mat('Hair.08 | Glint', '#9C7F88', .28, 0),
        'trace': mat('Hair.09 | Fine contour', '#392C37', .46, .25),
    }


def _smooth(rows, steps):
    """Hermite segments with shape-preserving slopes on monotone intervals."""
    n=len(rows)
    slopes=[]
    for i,p in enumerate(rows):
        if i==0:
            slope=[y-x for x,y in zip(p,rows[1])]
        elif i==n-1:
            slope=[y-x for x,y in zip(rows[-2],p)]
        else:
            slope=[]
            for before,here,after in zip(rows[i-1],p,rows[i+1]):
                l=here-before
                r=after-here
                slope.append(0. if l*r<=0 else 2*l*r/(l+r))
        slopes.append(slope)
    result=[]
    for i in range(n-1):
        for j in range(steps):
            t=j/steps
            h=t*t*(3-2*t)
            result.append([(1-h)*a+h*b+t*(1-t)*((1-t)*c-t*d)
                           for a,b,c,d in zip(rows[i],rows[i+1],slopes[i],slopes[i+1])])
    result.append(rows[-1])
    return result


def _mirror(rows,s):
    return [(s*x,y,z,w,b,s*a,*[s*v for v in opt]) for x,y,z,w,b,a,*opt in rows]


def _highlight(name, rings, normals, rows, m):
    """A thin closed inlay following the lock surface, not a camera-facing decal."""
    count=len(rings[0]); half=count//2
    pts=[];fs=[]
    # Outward face runs from front-view left to right.
    def on(i,u):
        x=max(0,min(len(rings)-1.00001,i))
        k=int(x);v=x-k
        a=max(0,min(half-.0001,acos(max(-.999,min(.999,u)))*count/(2*pi)))
        j=int(a);d=a-j
        f=rings[k][j].lerp(rings[k][j+1],d)
        g=rings[k+1][j].lerp(rings[k+1][j+1],d)
        return f.lerp(g,v),normals[k].lerp(normals[k+1],v).normalized()
    steps=[]
    for r,s in zip(rows,rows[1:]):
        steps.append(r)
        for sample in range(floor(r[0])+1,floor(s[0])+1):
            if s[0]-sample>.002 and sample-r[0]>.002:
                t=(sample-r[0])/(s[0]-r[0])
                steps.append(tuple(a+(b-a)*t for a,b in zip(r,s)))
    steps.append(rows[-1])
    for loc,uc,w in steps:
        a,u=on(loc,uc-w)
        b,v=on(loc,uc+w)
        c,h=on(loc,uc)
        pts.extend([a+u*.27,c+h*.27,b+v*.27,b-v*.57,a-u*.57])
    for i in range(len(steps)-1):
        for j in range(5):
            a=5*i+j;b=5*i+(j+1)%5
            fs.append((a+5,b+5,b,a))
    k=len(pts)
    fs.extend([(0,1,2,3,4),(k-1,k-2,k-3,k-4,k-5)])
    ob=mesh(name,pts,fs,m,smooth=False)
    ob['detail']='drawn seam' if name.startswith('H.Trace.') else 'reflective inlay'
    return ob


def _lock(name,sections,colors,base='base',back='dark',sides=16,steps=4,highlight=None,bow=.0043):
    """Closed, twisted, tapered lens. A rounded top and pointed clump ends."""
    rows=_smooth([list(r) if len(r)==7 else list(r)+[0.] for r in sections],steps)
    verts=[];fs=[];ids=[]
    rings=[];normals=[]
    path=[Vector(r[:3]) for r in rows]
    for i,r in enumerate(rows):
        x,y,z,w,d,ang,fall=r
        tangent=(path[min(i+1,len(rows)-1)]-path[max(i-1,0)]).normalized()
        a=radians(ang)
        axis=Vector((cos(a),sin(a),0))
        # Keep the bottom cut independent of cross-sectional roll.
        normal=tangent.cross(axis).normalized()
        assert normal.length>.99,(name,'degenerate cross section')
        section=[]
        for j in range(sides):
            theta=j*2*pi/sides
            u=cos(theta);v=sin(theta)
            h=(1.0-.12*u*u)*d*v-bow*(w*u)**2
            p=path[i]+axis*(w*u)+normal*h
            p.z+=fall*u
            section.append(p)
        rings.append(section);normals.append(normal);verts.extend(section)
    for i in range(len(rows)-1):
        for j in range(sides):
            a=i*sides+j;b=i*sides+(j+1)%sides
            fs.append((a,b,b+sides,a+sides))
            ids.append(0 if j<sides//2 else 1)
    # Close both curved ends with a triangle fan in the local normal section.
    for ring,target,ci in ((0,0,1),(len(rows)-1,-1,0)):
        center=len(verts)
        verts.append(sum(rings[target],Vector((0.,0.,0.)))/sides)
        for j in range(sides):
            p=ring*sides+j
            q=ring*sides+(j+1)%sides
            fs.append((p,q,center) if ring else (q,p,center))
            ids.append(ci)
    ob=mesh('H.'+name,verts,fs,[colors[base],colors[back]],mids=ids)
    for end in ob.data.polygons[-2*sides:]:end.use_smooth=False
    ob['root_to_tip_rings']=len(rows)
    ob['ring_size']=sides
    if highlight:
        for i,(color,spec) in enumerate(highlight):
            _highlight(('H.Trace.' if color=='trace' else 'H.Shine.')+name+'.%02d'%i,rings,normals,[(k*steps,u,w) for k,u,w in spec],colors[color])
    return ob


def _eval(rows,x):
    if x<=rows[0][0]:return rows[0][1:]
    for r,s in zip(rows,rows[1:]):
        if x<=s[0]:
            t=(x-r[0])/(s[0]-r[0])
            return tuple(a+(b-a)*t for a,b in zip(r[1:],s[1:]))
    return rows[-1][1:]


# Sagittal and transverse dimensions of the continuous foundation. The new
# cranium is considerably deeper in the upper forehead than the old form.
_GUIDE=_smooth([
    (1215,47,-33,36),(1236,62,-49,52),(1260,81,-71,71),(1280,94,-86,91),
    (1300,101,-96,104),(1320,105,-103,110),(1340,108,-113,112),
    (1362,109,-122,113),(1385,108,-125,112),(1404,105.5,-124,109),
    (1424,101,-119,104),(1444,94,-112,96),(1462,85,-103,85),
    (1479,72,-87,71),(1491,56,-68,54),(1500,38,-47,34),
    (1505,23,-31,17),(1507,12,-19,6),(1507.8,0,-6,-6)
],6)

def _polar(phi,z,add=0):
    width,front,back=_eval(_GUIDE,z)
    t=radians(phi)
    return (width+add)*sin(t),(back+front)/2-((back-front)/2+add)*cos(t)

def _dome(c):
    """Double-sided closed cap, with an earlobe-to-nape hem."""
    nr=28
    seg=96
    verts=[];fs=[];mids=[]
    # Around the root of the ear the wide side volume gives way to a
    # thinner, closer-fitting underlayer. Neither part clips the new pinna.
    hem=_smooth([(0,1419),(16,1418),(27,1412),(42,1392),(55,1370),(69,1339),
                 (77,1323),(83,1326),(89,1346),(96,1352),(103,1347),
                 (107,1333),(109,1300),(114,1289),(119,1273),(133,1264),
                 (154,1257),(171,1255),(180,1252)],6)
    for inward in (0,1):
        start=len(verts)
        verts.append((0,-6,1507.8-6*inward))
        for i in range(1,nr+1):
            for j in range(seg):
                phi=j*360/seg
                theta=min(phi,360-phi)
                bottom=_eval(hem,theta)[0]
                q=i/nr
                z=1507.8-(1507.8-bottom)*(1-cos(q*pi/2))
                x,y=_polar(phi,z,-5*inward*min(1,2*q))
                z+=inward*(-6+8*q)
                verts.append((x,y,z))
        for j in range(seg):
            a=start+1+j
            b=start+1+(j+1)%seg
            fs.append((start,b,a) if inward else (start,a,b));mids.append(2 if inward else 0)
            for i in range(nr-1):
                f=(a,a+seg,b+seg,b)
                fs.append(f[::-1] if inward else f)
                mids.append(2 if inward else (1 if i>nr-5 else 0))
                a+=seg;b+=seg
    k=1+(nr-1)*seg
    for j in range(seg):
        a=k+j;b=k+(j+1)%seg
        fs.append((a,start+a,start+b,b));mids.append(2)
    mesh('H.Crown | tailored cap',verts,fs,[c['top'],c['base'],c['well']],mids=mids)

def _pearl(t,drift=1,shift=0,wide=1,streak=False):
    """A cluster of unequal tapered facets sunk into the curved lock."""
    def mark(offset,u,slope,height,width,material):
        x=t+offset
        return material,[(x+dt*height,shift+drift*(u+slope*dt),max(.006,w*wide*width))
                   for dt,w in [(-1,0),(-.4,.77),(.04,1),(.27,.93),(.88,.05),(1,0)]]
    result=[
        mark(-.04,-.38,.12,.20,.079,'light'),mark(.015,-.13,.15,.31,.162,'light'),
        mark(-.009,.082,.14,.18,.111,'light'),mark(-.087,.285,.092,.19,.052,'light')]
    if streak:
        result.append(mark(.06,-.16,.115,.13,.075,'glint'))
        result.append(mark(.10,.52,.066,.12,.035,'light'))
    return result

def _back(c):
    """Two interleaved lengths above the nape, topped by crown-to-tip blades."""
    def sections(rows):
        parts=[]
        for phi,z,off,w,d,twist in rows:
            x,y=_polar(phi,z,off)
            parts.append((x,y,z,w,d,phi+twist))
        return parts
    # A curved ear-root backing protects the seam under the upper tufts.
    for sign in (-1,1):
        side='L' if sign>0 else 'R'
        _lock('Root.'+side,_mirror([
             (87,11,1405,13,4,96),(84,14,1370,37,9,97),(73.0,16,1345,34,5,100),
             (68,17,1324,32,5,102),(64,15,1305,32,5,104),
             (64,14,1291,31,7,105),(62,17,1273,25,8,106),(58,17,1254,12,5,113),
             (52,21,1240,.18,.14,116)],sign),c,'dark','well',sides=14,bow=.0055)
    # Staggered, asymmetrical tips in the dark lower collar.
    for i,(p,h,swirl,bend) in enumerate([
        (114,1251,0,6),(127,1239,-2,7),(141,1246,6,-1),(157,1233,10,6),
        (171,1241,3,2),(182,1230,1,13),(195,1237,-6,3),(208,1244,-6,1),
        (222,1239,-7,7),(237,1251,4,7),(248,1248,1,6)]):
        _lock('Nape.%02d'%i,sections([
          (p+3,1402,-13,13,4,0),(p+2,1360,-4,20,8,-2),
          (p,1325,-3.5,21,8,0),(p+.12*swirl,1298,0,20,8,3),
          (p+.25*swirl,1280,3,17,7.5,3),(p+.58*swirl,1265,5,12.6,6.7,2),
          (p+.86*swirl,h+.40*(1265-h),bend-1.5,6.8,3.6,7),(p+swirl,h,bend+2,.23,.18,12)]),c,
          'dark' if i%3 else 'base','well',sides=12,steps=3)
    for i,(p,h,swirl) in enumerate([(117,1267,-2),(136,1256,-6),(154,1246,8),
              (174,1239,10),(190,1252,-5),(210,1248,-1),(229,1261,4),(243,1269,4)]):
        _lock('Nape.Slice.%02d'%i,sections([
            (p,1352,0,6,1,0),(p,1318,2.2,14,5,4),(p,1290,8,13,6.4,3),
            (p+.38*swirl,(1290+h)/2,10,8.7,5,-6),(p+swirl,h,12,.22,.17,-8)]),c,
            'base' if i%3!=1 else 'dark','well',sides=12,steps=3)

    # Overlapping rounded tufts from the part. The lower two stations roll
    # away from the mastoid to open small V-shaped spaces into the undercut.
    for i,(phi,h,sweep,tipoff,width) in enumerate([
        (115,1281,-4,19,24),(132,1294,-8,16,24),(149,1287,-9,12,21),
        (164,1298,5,10,22),(180,1287,-2,13,26),(197,1292,-4,11,23),
        (213,1292,8,15,21),(229,1298,8,14,23),(246,1281,4,18,22)]):
        spark=_pearl(2.55+(i%4-1)*.062,drift=1 if i<5 else -1,wide=.82,streak=(i%4==0))
        if i in (2,6):spark=spark[1:3]
        if i in (1,7):spark=spark[:1]+spark[2:3]
        if i in (3,5):spark=spark[1:2]
        if i in (1,3,6,8):
            spark.append(('trace',[(.66,-.20,.005),(1.35,-.29,.018),(2.1,-.41,.024),
                                   (3.1,-.39,.017),(3.93,-.36,.007)]))
        if i in (0,2,3,5,7,8):
            spark.append(('trace',[(4.83,.49,.005),(5.5,.41,.022),(6.4,.34,.031),
                                   (7.06,.33,.035),(7.82,.22,.009)]))
        _lock('Bob.%02d'%i,sections([
            (phi-10,1503,-6,8,2,-3),(phi-6,1485,-6,16,5,-2),
            (phi-3.6,1456,-3.1,width*.86,6.7,.6),(phi-2,1421,-.9,width,7.8,-3),
            (phi,1387,.3,width,8,-2),(phi+.14*sweep,1350,1.6,width,8.6,0),
            (phi+.31*sweep,1328,4,width*.86,8.3,3),
            (phi+.57*sweep,h+.49*(1328-h),8.5,width*.58,6,-3),
            (phi+.82*sweep,h+.19*(1328-h),tipoff*.77,width*.25,3.25,-6),
            (phi+sweep,h,tipoff,.22,.17,-10)]),c,
            'top','dark',sides=16,steps=4,highlight=spark)

    for i,(p,h,v) in enumerate([(120,1308,-7),(143,1291,-7),(166,1279,9),
                                (192,1282,-9),(214,1293,6),(241,1307,7)]):
        _lock('Bob.Accent.%02d'%i,sections([
            (p,1380,1.5,2,1,3),(p,1341,8,9,4,-4),
            (p+.29*v,h+.60*(1341-h),12,8.8,4.1,-6),
            (p+.7*v,h+.23*(1341-h),14,4,2.4,-9),
            (p+v,h,20,.17,.14,-9)]),c,'base','dark',sides=12,steps=3)


def _fringe(c):
    # The sweep begins to the character's right. Its broad, oblique end
    # sits between the eyes. Four separate upper blades create skin breaks.
    _lock('Fringe.01 | diagonal part',[
        (-2,-21,1505.4,6,2,-3),(-7,-57,1496,19,5.9,-5),
        (-13,-96,1465,29,7.4,-6),(-14,-118.5,1428,32.8,8.2,-6),
        (-11,-126.7,1397,29,8.5,-5),(-6,-126.3,1376,22,7,-4),
        (-1,-121.2,1366.7,17.6,4.5,-1,-1.4),(2,-118.3,1360.8,14,2.1,1,-2.4),
        (4.0,-115.7,1356.8,11.6,.4,2,-3.50)],c,'top','dark',sides=20,bow=.00094,
        highlight=_pearl(2.75,1,-.08,1.07,True)+[
           ('trace',[(1.13,-.3,.004),(2,-.29,.012),(3.15,-.23,.018),
                     (4.32,-.13,.023),(5.25,.033,.026),(6.32,.27,.004)])])
    _lock('Fringe.02 | soft split',[
        (-11,-55,1491,4,2,-4),(-8.4,-94,1469,4.6,2.9,-2),
        (-9.4,-121,1442,2.9,1,-1),(-9.1,-130.1,1428,2.2,1.2,-1),
        (-7,-134.3,1411,2.7,1.4,2),(-1,-135,1396,3.1,1.55,4),
        (7,-132.6,1380,3.6,1.7,7),(15,-127.1,1372,2.2,1.2,10),
        (19.1,-119.3,1362.8,.18,.11,14)],c,'base','dark',sides=10)
    bangs=[
      ('R.inner',2.73,1,[
        (-9,-31,1496,6,3,-7),(-19,-65,1487,16,5,-12),
        (-30,-99,1459,17,7,-15),(-36,-117.9,1423,14.2,7,-17),
        (-36,-122.6,1393,9.2,5.5,-15),(-30,-120.9,1377,5.6,3.6,-13),
        (-20,-116.1,1363.6,.18,.14,-9)]),
      ('R.fine',2.85,-1,[
        (-22,-28,1496,4,2,-10),(-36,-62,1479,13,5.5,-20),
        (-48,-93,1450,16,6.6,-23),(-55,-108.4,1416,14,6,-25),
        (-56,-112,1394,7,4.7,-24),(-55,-110,1376,4.2,3,-19),
        (-49.2,-107.8,1364,.13,.11,-17)]),
      ('L.inner',2.6,1,[
        (3,-32,1502,6,2.7,6),(13,-74,1482,17,6,11),
        (24,-104,1452,22,7.8,14),(28,-120.8,1419,17,7.3,15),
        (35,-123.5,1394,10.3,6.1,16),(42,-119,1376,6.4,4.6,20),
        (50.7,-109.1,1365,.18,.15,22)]),
      ('L.fine',2.48,-1,[
        (12,-37,1494.4,6,3,13),(33,-76,1476,17,6.1,20),
        (44,-101.5,1444,18,7.3,24),(52,-110.4,1411,16.3,7.6,24),
        (57.7,-110.6,1388,9.6,6.2,29),(63,-105,1370,5.3,3.5,27),
        (68.9,-92,1364.8,.18,.14,29)])]
    for i,(name,t,k,rows) in enumerate(bangs):
        streaks=_pearl(t,k,0,.82)[:3]
        if i%2:streaks=streaks[::2]
        _lock('Fringe.%02d | '%(3+i)+name,rows,c,'top','dark',sides=14,highlight=streaks)

def _side(c,s):
    suffix='.L' if s>0 else '.R'
    def lock(name,rows,base='top',back='dark',n=16,detail=None,**kwargs):
        if detail:
            detail=[(color,[(k,u*s,w) for k,u,w in group]) for color,group in detail]
        return _lock(name+suffix,_mirror(rows,s),c,base,back,n,highlight=detail,**kwargs)
    # Shallow roots form the parting over the common crown.
    lock('Crown.Part',[
        (2,-7,1505.8,2,1,35),(12,-17,1505.7,8,2.8,39),
        (25,-36,1500.4,13.5,3.7,46),(39,-54,1489,14,4.3,42),
        (49,-68,1477,10,3.8,39),(52,-80,1458,6,2.1,38),
        (52,-83,1441,.19,.14,39)],n=14,
        detail=[('trace',[(.4,.1,.01),(.85,.17,.057),(1.8,.22,.05),
                        (2.7,.34,.038),(3.65,.39,.009)])])
    # At their roots the two adjacent panels nest over the foundation.
    # Below the brow the front blade turns inward across the cheek, while
    # the following one stays nearly vertical to leave the ear uncovered.
    lock('Temple.Frame',[
        (14,-20,1502,6,2,22),(38,-59,1485,19,6.3,25),
        (62,-86,1452,24.1,8,33),(79,-89,1418,23,8.8,39),
        (92,-80,1382,22,10,45),(97,-62,1349,21.3,9.8,49),
        (95,-54.1,1319,20,9.1,46),(88,-53,1289,18,8.9,41),
        (79,-52,1264,14.7,7.8,36),(66,-56,1243,8.1,5.2,32),
        (51,-66,1229,.23,.16,29)],n=18,detail=_pearl(2.42,1,-.08,1.15,True)+[
         ('trace',[(.98,-.41,.007),(1.54,-.28,.025),(2.24,-.18,.029),
                   (3.17,-.16,.021),(4.17,-.17,.006)]),
         ('trace',[(5.21,.12,.004),(6.2,.13,.027),(7.25,.16,.035),
                   (8.15,.25,.036),(9.4,.43,.009)])])
    lock('Temple.Cheek',[
        (48,-68,1460,3,1.7,34),(66,-91,1433,12,5.7,38),
        (79,-92,1399,10.8,5,38),(85,-79,1366,8.1,5.8,41),
        (87,-68,1341,7.7,4.5,44),(81,-67,1322,6.5,3.7,48),
        (72.5,-74,1307,4.5,2.9,43),(58.1,-85,1290,.17,.13,32)],'base',n=12)
    lock('Temple.Side',[
        (24,-14,1501,8,3,40),(56,-41,1481,23,6.3,50),
        (84,-56,1451,26,8.4,58),(100,-58,1412,29,9.1,63),
        (108,-53,1374,28,9,70),(111,-32,1334,26.5,10,75),
        (108,-28,1308,24.8,9.4,74),(101,-26,1282,19,8.6,73),
        (89,-30,1258,12,6.1,67),(75,-39,1237,.24,.17,62)],
        n=18,detail=_pearl(2.29,1,.1,1.05)+[
           ('trace',[(.7,-.42,.007),(1.3,-.48,.02),(2.3,-.52,.022),
                     (3.4,-.51,.018),(4.1,-.44,.005)]),
           ('trace',[(4.76,.04,.005),(5.54,.16,.028),(6.5,.23,.031),
                     (7.12,.21,.028),(8.57,.40,.005)])])
    lock('Temple.Earline',[
        (42,-16,1492,9,3.5,61),(75,-30,1468,23,7.7,72),
        (99,-28,1425,27,8.2,80),(110,-24,1388,26,8.3,89),
        (115,-18,1362,24,7.1,99),(116,-5,1348,9,4.3,105),
        (112,2.2,1334,.23,.18,108)],n=16,
        detail=_pearl(1.97,-1,.1,.8)[:2])
    lock('Temple.Filament',[
        (108,-36,1390,5,2,83),(112,-34,1352,8,4,88),
        (116,-34,1320,8.8,4.7,80),(111,-37,1292,7.2,4,72),
        (105,-43,1276,3.8,2.5,69),(95,-50,1262,.2,.14,70)],'base','dark',n=12)
    # Paired upward-turning wings give both the front and profile their
    # characteristic flare. They pass behind the ear rather than over it.
    lock('Wing.Outer',[
        (54,7,1481,6,3.6,92),(85,12,1455,21,7.8,96),
        (102,16,1420,28,9.2,100),(109,26,1385,28,10.1,104),
        (112,43,1352,24,8.4,112),(117,54,1332,18.5,7.3,117),
        (126,64,1319,11.2,4.6,125),(141,77,1311,.21,.14,127)],
        n=16,detail=_pearl(1.76,1,0,.91)[:3])
    lock('Wing.Rear',[
        (56,38,1471,9,3,112),(77,60,1433,23,7.3,125),
        (83,72,1402,26,9.4,133),(86,80,1368,25,8.9,134),
        (89,88,1342,22,8.1,137),(90,100,1322,13,6.1,140),
        (88,129,1309,.18,.14,145)],n=16,
        detail=_pearl(.99,1,0,.81)[:1])
    lock('Wing.Fold',[
        (98,32,1415,5,2,101),(109,36,1371,20,8,105),
        (109,46,1336,19,7.1,111),(114,49,1305,16,7.1,114),
        (115.2,49,1281,8,4.8,109),(111,42,1261,.21,.17,104)],
        'base','dark',n=14)
    lock('Wing.Spur',[
        (88,67,1390,6,3,125),(95,69,1349,16,7,126),
        (97,76,1320,17,8.3,128),(95,83,1298,14,7,129),
        (90,86,1284,8.3,4.2,129),(81,86,1267,.16,.1,130)],'base','dark',n=14)
    lock('Temple.Behind',[
        (93,42,1360,8,3,113),(99,46,1331,16,7,115),
        (98,40,1301,17,8,117),(88,33,1277,12,5.5,115),
        (68,16,1243,.21,.14,113)],'base','well',n=14)
    # Inner sideburn and the two forward nape tips bridge the gap behind
    # the ear, continuing down close to the side of the neck.
    lock('Temple.Inner',[
        (96,-12,1388,4,2.2,84),(92,-9,1355,10,5,86),
        (90,-7,1333,12.3,4,85),(89,-6,1314,9.7,3.8,82),
        (80,-6,1294,12,6,81),(74,-10,1273,15,6.4,77),
        (71,-16,1252,12,5.9,75),(68,-22,1237,7,3.4,68),
        (65,-28,1228,.17,.12,61)],'base','well',n=14)
    lock('Nape.Fold',[
        (65,7,1305,5,2,101),(65,3,1281,18,7,96),
        (63,-2,1264,20,8.2,94),(60,-7,1248,18.5,6.2,88),
        (57,-15,1232,11.4,3.5,84),(56,-18,1225,.21,.15,81)],'dark','well',n=14)
    lock('Nape.Soft',[
        (52,15,1282,4,2,121),(54,12,1266,13,5,114),
        (51,9,1248,12,5.8,108),(49,6,1239,8,4,103),
        (47,1,1228,.18,.13,99)],'dark','well',n=12)
    lock('Temple.Curl',[
        (70,55,1320,6,2,127),(80,56,1296,13.5,6.4,128),
        (81,50,1275,12,5.4,124),(76,44,1257,9,4.8,119),
        (70,41,1248,4,3.2,118),(68,42,1239,.18,.14,113)],'base','well',n=12)
    lock('Bob.Spline',[
        (24,99,1402,5,2,164),(29,111,1353,15,5.4,164),
        (28,114,1324,15,7.6,162),(28,113.4,1300,12,6.1,162),
        (28,108,1280,6,3.9,166),(24,98,1263,.18,.14,165)],'base','dark',n=14)
    lock('Temple.Tuck',[
        (80,37,1348,5,2,102),(83.5,35,1323,11,3.9,108),
        (78.5,25.7,1305,14.1,4.5,114),(74,15,1293,17,4.7,109),
        (68,13,1278,14,5,109),(67,16,1257,.18,.14,120)],'dark','well',n=14)
    lock('Temple.Under',[
        (61,21,1339,4,2,102),(61,21,1307,16,5,108),
        (71,19,1285,20,7,113),(67,13,1263,14,6.5,118),
        (59,6,1248,.2,.13,123)],'dark','well',n=12)
    # Two chest locks with an outward roll before they taper either side of
    # the existing gold brooch. The two shorter ends diverge individually.
    lock('Sidelock',[
        (93,-32,1391,7,4,62),(94,-30,1354,18,9,75),
        (91,-25,1315,21,11,77),(84,-24,1285,22,11.2,64),
        (77,-28,1251,20,10.8,39),(75,-45,1220,17.3,9.8,25),
        (79,-66,1191,16.8,9.5,14),(80,-84,1160,17,10,7),
        (75.2,-104,1134,15,9,12),(65.3,-124.5,1112,12.4,8,17),
        (51,-137,1091,8.2,5.8,21),(36.7,-143.6,1079,4.3,3.4,26),
        (24,-145,1072,.19,.16,31)],'tip','base',n=18,bow=.0023,
        detail=_pearl(6.48,-1,.08,.75)+[
            ('trace',[(4.14,.52,.004),(5,.58,.028),(6.48,.53,.036),
                      (7.63,.58,.037),(8.9,.47,.031),(10.51,.31,.005)])])
    lock('Sidelock.split',[
        (68,-47,1228,4,1.5,21),(66,-69,1199,5.4,3.1,14),
        (63,-86,1170,5.6,3.4,1),(58,-104,1140,4.6,3.1,3),
        (52,-122,1118,3.4,2.2,14),(40,-135,1100,.15,.12,26)],
        'base','dark',n=12,bow=.0021)
    lock('Sidelock.Outer',[
        (81,-67,1178,3,1.7,26),(90,-85,1155,5.2,3.6,20),
        (90,-96,1130,4.2,2.8,16),(86,-108,1107,2.8,1.9,21),
        (76,-121.7,1094,.17,.11,30)],'base','dark',n=12,bow=.002)

def build():
    c=_materials()
    _dome(c)
    _back(c)
    _fringe(c)
    for s in (-1,1):_side(c,s)
