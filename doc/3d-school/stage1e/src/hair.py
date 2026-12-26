"""School hair, editable closed locks built from hand-authored cross sections in mm.

A section is (x, y, z, half-span, half-depth, roll around Z[, tip fall]).
Coordinates are in the approved S0 front frame. The master fringe, temple
flick and lapel locks are independent examples of the three profile types.
"""
from math import radians, sin, cos, pi, floor, acos, degrees
from mathutils import Vector
from common import mat, mesh


def _materials():
    # Soft purple undertone at the roots, warmer sienna in the light.
    return {
        'well': mat('Hair.01 | Underlayers', '#382F39', .53, .66),
        'base': mat('Hair.02 | Cocoa brown', '#514147', .68, .68),
        'top': mat('Hair.03 | Crown', '#5C4A51', .59, .69),
        'tip': mat('Hair.04 | Mahogany', '#665054', .56, .75),
        'dark': mat('Hair.06 | Deep fold', '#413C45', .65, .51),
        'light': mat('Hair.07 | Reflection', '#82676B', .28, 0),
        'glint': mat('Hair.08 | Glint', '#93767B', .28, 0),
        'trace': mat('Hair.09 | Fine contour', '#392F36', .46, .25),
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


def _lock(name,sections,colors,base='base',back='dark',sides=12,steps=3,highlight=None):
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
            h=(1.0-.14*u*u)*d*v
            p=path[i]+axis*(w*u)+normal*h
            p.z+=fall*u
            section.append(p)
        rings.append(section);normals.append(normal);verts.extend(section)
    for i in range(len(rows)-1):
        for j in range(sides):
            a=i*sides+j;b=i*sides+(j+1)%sides
            fs.append((a,b,b+sides,a+sides))
            ids.append(0 if j<sides//2 else 1)
    start=tuple(reversed(range(sides)))
    end=tuple(range(len(verts)-sides,len(verts)))
    fs.extend([start,end]);ids.extend([1,0])
    ob=mesh('H.'+name,verts,fs,[colors[base],colors[back]],mids=ids)
    ob.data.polygons[-1].use_smooth=False
    ob.data.polygons[-2].use_smooth=False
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


def _cap(colors):
    # Upper and posterior hair shell. Its hem curves around the ears.
    levels=[
        (1220,47,-44,57),(1240,68,-57,67),(1260,87,-77,82),
        (1280,99,-90,93),(1300,107,-103,103),(1320,109,-112,109),
        (1345,110,-114,113),(1370,111,-115,114),(1395,110,-116,114),
        (1420,107,-114,109),(1440,102,-110,101),(1460,93,-99,90),
        (1478,85,-88,80),(1493,67,-70,62),(1502,48,-50,42),
        (1507,30,-33,21),(1509,18,-23,10),(1510,0,-7,-7),
    ]
    profile=_smooth(levels,4)
    rim=_smooth([(0,1418),(20,1414),(37,1395),(57,1361),(80,1354),
                 (91,1351),(103,1300),(117,1272),(139,1258),(155,1255),(180,1248)],4)
    seg=56;nr=17
    vs=[];fs=[];ids=[]
    for inward in range(2):
        offset=len(vs)
        pole=Vector((0,-7,1510-5*inward));vs.append(pole)
        for i in range(1,nr+1):
            for j in range(seg):
                t=j*2*pi/seg
                az=degrees(min(t,2*pi-t))
                low=_eval(rim,az)[0]
                z=1510-(1510-low)*(1-cos(i/nr*pi*.5))
                width,front,back=_eval(profile,z)
                x=width*sin(t);y=(back+front)*.5-(back-front)*.5*cos(t)
                if inward:
                    x*=.947;y=.948*(y+5)-5
                    z+=-5*(1-i/nr)+3*(i/nr)
                vs.append((x,y,z))
        for j in range(seg):
            a=offset+1+j;b=offset+1+(j+1)%seg
            fs.append((offset,b,a) if inward else (offset,a,b))
            ids.append(2 if inward else 0)
            for i in range(nr-1):
                f=(a,a+seg,b+seg,b)
                fs.append(tuple(reversed(f)) if inward else f)
                ids.append(2 if inward else (1 if i>nr-4 else 0))
                a+=seg;b+=seg
    k=1+(nr-1)*seg
    for j in range(seg):
        a=k+j;b=k+(j+1)%seg
        fs.append((a,offset+a,offset+b,b));ids.append(2)
    return mesh('H.Crown | continuous foundation',vs,fs,[colors['top'],colors['dark'],colors['well']],mids=ids)


def _center(colors):
    # The cut is flatter on character's right, with a high corner over the left eye.
    return _lock('Fringe.01 | swept center',[
        (-4,-24,1504,7,2.3,-5),(-8,-56,1495,20,5.5,-5),
        (-10,-93,1468,29,7.1,-6),(-12,-117,1430,34,8.4,-5),
        (-10,-124,1400,31,8.5,-4),(-5,-125,1374,24,7.0,-1),
        (-1,-123,1356,19.5,5.0,1),(.4,-121,1346,15,3.7,3,-2),
        (2,-119.6,1342.8,13.6,1.8,4,-2.7),
        (4,-118.7,1341.6,11.8,.45,4,-2.8)],
        colors,'top','dark',sides=16,highlight=[
        ('light',[(2.24,-.27,.01),(2.36,-.16,.085),(2.46,-.10,.17),(2.63,-.02,.18),(2.86,.13,.052),(2.93,.165,.008)]),
        ('light',[(2.31,.15,.012),(2.52,.31,.062),(2.71,.43,.009)]),
        ('glint',[(2.32,-.72,.011),(2.52,-.60,.066),(2.68,-.52,.012)]),
        ('trace',[(2.9,-.14,.005),(3.55,-.16,.018),(4.42,-.16,.026),
                  (5.18,-.10,.03),(5.97,.01,.026),(6.83,.17,.015),(7.97,.22,.005)])])


def _flick(colors,s):
    # Outer flare. Its apical turn and underside are visible beyond the bob.
    return _lock('Wing.'+('L' if s>0 else 'R'),_mirror([
        (61,15,1486,12,3,100),(87,23,1458,19,7.5,98),
        (105,23,1418,24,9.2,95),(115,22,1372,25,8.5,94),
        (121,21,1343,21,7.6,93),(130,20,1321,16,6.1,95),
        (141,19,1308,8,3.5,97),(153.0,17,1302.5,.26,.24,98)],s),
        colors,'top','dark',sides=12)


def _sidelock(colors,s):
    # A framing lock comes down in front of the shoulder and curls alongside the clasp.
    label='L' if s>0 else 'R'
    rows=_mirror([
        (101,-34,1405,8,4,56),(101,-40,1365,15.4,9.2,69),
        (98,-41,1326,18.2,10.2,65),(88,-45,1288,17.5,9.2,43),
        (77,-47,1252,16.0,8.8,29),(75,-53,1222,16.5,8.2,19),
        (77,-67,1191,17.2,9.6,13),(80,-80,1163,17.6,9.5,10),
        (78,-99,1137,16,8.8,13),(67,-122,1113,12.6,7.2,17),
        (51,-136,1090,8.2,5,20),(38,-143,1078,4.8,3,25),
        (23.7,-143.8,1071,.24,.18,30)],s)
    detail=[
        ('light',[(6.68,.14,.008),(6.84,.11,.112),(6.98,.01,.202),(7.11,-.07,.15),(7.24,-.16,.01)]),
        ('light',[(6.93,.51,.011),(7.02,.46,.086),(7.26,.27,.07),(7.42,.21,.01)]),
        ('light',[(6.75,-.37,.01),(6.9,-.47,.06),(7.03,-.52,.02)]),
        ('trace',[(4.21,.34,.009),(5.05,.44,.029),(5.93,.57,.036),(6.92,.65,.029),
                  (7.84,.62,.03),(8.92,.51,.034),(9.87,.50,.025),(10.8,.40,.01)])]
    details=[(color,[(t,f*s,w) for t,f,w in vals]) for color,vals in detail]
    _lock('Sidelock.'+label,rows,colors,'tip','base',sides=14,highlight=details)
    _lock('Sidelock.split.'+label,_mirror([
        (71,-55,1231,2.4,1.1,4),(65,-69,1197,3.5,2.3,3),
        (66,-83,1161,4.5,2.6,10),(63,-103,1136,3.4,1.8,3),
        (57,-124,1115,2.8,1.4,18),(47,-132,1098,1.4,.9,31),
        (39,-134,1091,.18,.12,32)],s),colors,'base','dark',sides=8,steps=2)


def representative():
    """Three non-animated geometry studies. Optional standalone inspection only."""
    colors=_materials()
    _center(colors)
    _flick(colors,1)
    _sidelock(colors,1)


def build(study=False, fit=True):
    if study:
        return representative()
    c=_materials()
    _cap(c)
    _center(c)
    _bangs(c,fit)
    for s in (-1,1):
        _flick(c,s)
        _sidelock(c,s)
        _temple(c,s,fit)
    _back(c)


def _bangs(c,fit):
    # One narrow flyaway traces the diagonal edge of the centre lock.
    _lock('Fringe.02 | side split',[
        (-5,-50,1491,3,1.5,-4),(-8,-89,1470,6,3,-1),(-6,-117,1435,2,1,0),
        (-5.8,-129.0,1425,.55,.4,0),(-5,-132.6,1413,.8,.52,1),
        (-2,-133.6,1400,1.7,.96,2),(3.7,-132.2,1384,2.3,1.5,3),
        (12,-129.5,1367,2.3,1.5,8),(18.5,-124.8,1359,1.8,1.2,11),
        (23.5,-118,1351,.15,.10,15)],c,'base','dark',sides=10)
    # Three finer locks leave two asymmetrical pieces of forehead visible.
    rows=[
        [('R','inner'),[(-11,-60,1486,5,2,-14),(-27,-87,1468,12,5,-17),
                        (-34,-110,1436,14.5,6,-18),(-38,-121,1407,8,4.7,-15),
                        (-32,-124,1381,5.1,3.3,-12),(-27,-121,1366,3,2,-9),
                        (-22,-117,1353,.15,.12,-8)]],
        [('R','fine'),[(-21,-47,1492,5,2,-15),(-36,-80,1473,11,5,-19),
                        (-49,-100,1443,12,5,-22),(-57,-108,1413,9.5,5,-19),
                        (-59,-110,1389,5.6,3.5,-18),(-60,-109,1373,2.8,1.8,-15),(-57,-107,1356,.15,.12,-10)]],
        [('L','inner'),[(5,-39,1498,7,3,12),(13,-78,1480,12,5,15),
                        (21,-103,1454,16,7,17),(26,-119,1416,12.6,6,14),
                        (32,-121,1391,6.9,3.5,12),(40,-117,1374,4.6,2.8,13),(52,-110,1356,.15,.12,15)]],
        [('L','fine'),[(17,-49,1490,4,2.7,14),(33,-86,1468,13,6,21),
                       (43,-107,1431,16.7,6,25),(53,-109,1396,13.7,5,24),
                       (60,-101,1376,6.4,3.7,22),(64,-96,1366,2.9,2.1,19),(65,-94,1358,.15,.12,20)]]
    ]
    for i,((side,name),seq) in enumerate(rows):
        ref=(2.10,2.10,2.32,1.81)[i]
        fine=_lock('Fringe.%02d | %s.%s'%(3+i,name,side),seq,c,'top','dark',sides=10,
            highlight=[('light',[(ref-.31,-.3,.01),(ref-.2,-.26,.21),
                                    (ref,-.17,.24),(ref+.09,-.10,.07),(ref+.18,-.06,.01)])])
        if fit and side=='L' and name=='fine':
            # Clear the forehead without changing frontal X/Z or the inlays.
            for v in fine.data.vertices:
                t=min(1,max(0,(1384-v.co.z*1000)/17))
                v.co.y-=.0028*t*t*(3-2*t)
            fine.data.update()


def _temple(c,s,fit):
    """Face framing bob. Ear channel is behind the longer lock."""
    label='L' if s>0 else 'R'
    # Each main blade begins high on the crown and continues to the cheek.
    # It changes from steep to shallow yaw at its tip.
    def strand(name,seq,base='top',sh='dark',n=12,steps=3,h=None):
        shine=None if not h else [(m,[(t,f*s,w) for t,f,w in vals]) for m,vals in h]
        return _lock('Temple.'+name+'.'+label,_mirror(seq,s),c,base,sh,n,steps,shine)
    strand('Frame',[
        (20,-31,1499,11,5,18),(43,-65,1480,23,7.5,24),
        (65,-83,1453,23,7.9,32),(81,-81,1423,22,8.5,35),
        (92,-76,1386,21,9.8,39),(99,-66,1352,21,9,39),
        (96,-64,1322,18,8.5,36),(90,-63,1296,17,8.2,34),
        (79,-64 if fit else -66,1270,14,7.3 if fit else 6.6,30),
        (67,-61 if fit else -62,1250,9,6.3 if fit else 5,26),
        (49,-58,1230,.24,.2,25)],n=14,h=[
        ('light',[(1.98,-.51,.01),(2.11,-.44,.07),(2.26,-.38,.25),(2.37,-.29,.17),(2.62,-.16,.01)]),
        ('light',[(2.22,.18,.011),(2.39,.32,.15),(2.51,.42,.12),(2.65,.49,.01)]),
        ('trace',[(.91,-.12,.004),(1.12,-.13,.03),(1.48,-.11,.049),
                  (1.92,-.04,.042),(2.45,.04,.035),(3,.08,.022),(3.77,.12,.004)]),
        ('trace',[(4.80,-.23,.005),(5.42,-.20,.022),(6.22,-.17,.034),
                  (7.21,-.22,.032),(7.98,-.32,.048),(8.87,-.34,.02),(9.18,-.26,.009)])])
    # An asymmetric slim arc toward the cheek, distinct from the longer contour.
    strand('Wisp',[
        (59,-60,1464,4,2,29),(75,-83,1426,10,4,28),
        (85,-80,1387,9,4,29),(88,-76,1357,7.3,4,31),
        (84,-75,1322,6.4,3.2,33),(75,-80,1307,4.1,2,30),
        (59,-91,1287,.15,.13,25)],'base','dark',n=10)
    arc=strand('Arc',[
        (26,-18,1501,12,5,35),(57,-42,1479,22,8,44),
        (83,-54,1453,26,8,55),(101,-47,1419,26,8,61),
        (111,-48,1386,24,9.3,64),(114,-43,1345,23,9.6,71),
        (113,-40,1311,22,9.8,73),(105,-40,1285,15,7,69),
        (90,-28,1260,.24,.18,68)],'top','base',h=[
        ('light',[(1.72,.28,.012),(1.88,.37,.12),(2.03,.49,.11),(2.21,.61,.01)]),
        ('light',[(1.80,-.57,.01),(2.04,-.23,.19),(2.14,-.15,.11),(2.39,.07,.021)])])
    if fit:
        # Blend out before the cheek and the hairline, retaining the ear opening.
        for v in arc.data.vertices:
            x,y,z=v.co*1000
            t=min(1,max(0,(1373-z)/32))
            u=min(1,max(0,(y+43)/19))
            f=min(1,max(0,(1335-z)/35))
            tip=min(1,max(0,(z-1260)/17))
            dx=min(6.7, max(0,127-abs(x)))
            v.co+=Vector((s*dx,11.8+3.1*f-dx,0))*(.001*t*t*(3-2*t)*u*u*(3-2*u)*tip)
        arc.data.update()
    # Backward-pointing blade above the ear.
    strand('Layer',[
        (55,-13,1490,8,4,62),(84,-26,1469,22,8,76),
        (103,-33,1434,25,8,83),(110,-29,1409,27,8.5,90),
        (114,-19,1381,25,7,94),(119,-1,1360,18,5,99),
        (120,26,1344,.25,.2,97)],'top','dark',n=12,h=[
        ('trace',[(2.6,.24,.003),(3.32,.20,.022),(4.03,.16,.028),
                  (4.85,-.06,.019),(5.51,-.19,.008)])])
    # Steeper little point just inside the outward flare.
    strand('Needle',[
        (114,15,1387,6,3,91),(122,14,1349,13,5,99),
        (122,11,1312,10,5,102),(119,6,1285,6,3,101),
        (110,-1,1263,.17,.13,95)],'top','base',n=10,steps=3)
    # Short inner hair point below the ear, ahead of the neck.
    strand('Nape',[
        (91,38,1385,14,5,104),(103,35,1341,18,8,109),
        (100,30,1306,20,9,112),(88,25,1275,19,8,113),
        (79,17,1255,12,5.5,109),(74,8,1230,.2,.12,95)],'dark','well',n=10,steps=2)

    strand('Blade',[
        (96,44,1382,7,3,111),(102,46,1341,18,8,117),
        (101,47,1306,19,7,115),(94,43,1275,18,6,118),
        (79,34,1261,13,4.5,124),(61,20,1240,.2,.12,124)],'base','well',n=10,steps=2)


def _back(c):
    def polar(rows):
        return [(r*sin(radians(ang)),-r*cos(radians(ang)),z,w,d,ang+tw) for ang,r,z,w,d,tw in rows]
    # Under-collar locks. Their tips turn loosely inwards toward the nape.
    for i,(phi,tip_d,tip_z,side) in enumerate([
         (106,94,1266,9),(123,91,1243,10),(141,82,1237,8),(160,80,1239,-2),
         (179,74,1220,6),(200,79,1232,-3),(218,86,1246,-8),
         (237,93,1240,-12),(254,90,1267,-6)]):
        _lock('Nape.%02d'%i,polar([
            (phi,92,1427,13,4,4),(phi,106,1382,21,8,2),
            (phi,111,1344,23,9,-4),(phi+side*.2,108,1307,23,9,-3),
            (phi+side*.25,101,1283,20,8,3),
            (phi+side*.5,(tip_d+103)/2,(1283+tip_z)*.5,12,6,7),
            (phi+side,tip_d,tip_z,.3,.2,11)]),c,'base' if i%3==1 else 'dark','well',sides=10,steps=2)
    # Thin overleaf shapes staggered against the underlayer.
    for i,(phi,swirl,ztip,tipr) in enumerate([
         (114,-8,1272,114),(131,-5,1293,118),(146,6,1285,112),
         (162,12,1294,114),(178,5,1278,110),(196,-5,1297,116),
         (213,-9,1287,112),(230,4,1297,118),(246,8,1277,112)]):
        detail=[]
        if i%3!=2:
            detail += [
                ('light',[(2.10,-.38,.012),(2.28,-.26,.16),(2.39,-.17,.19),(2.62,-.02,.012)]),
                ('light',[(2.18,.16,.012),(2.30,.23,.1),(2.41,.34,.012)])]
        if i in (1,3,5,7):
            detail += [('trace',[(1,-.1,.008),(1.34,-.02,.026),(1.96,.04,.036),
                                 (2.5,.12,.029),(2.9,.19,.019),(3.7,.23,.005)])]
        if i in (0,2,3,5,6,8):
            detail += [('trace',[(3.79,-.30,.005),(4.51,-.26,.022),(4.90,-.25,.03),
                                 (5.40,-.24,.032),(6.1,-.20,.037),
                                 (6.81,-.10,.048),(7.59,-.21,.01)])]
        _lock('Bob.%02d'%i,polar([
            (phi-6,18,1503,7,3,5),(phi-3,57,1487,14,5,5),
            (phi-2,88,1460,21,6,5),(phi,106,1426,21,7,5),
            (phi,114,1384,21,7,2),(phi+.04*swirl,116,1352,21,7,-2),
            (phi+.27*swirl,116,1328,15,6,-4),
            (phi+.55*swirl,(117+tipr)/2,(1328+ztip)/2,8.7,4.5,-9),
            (phi+swirl,tipr,ztip,.3,.22,-12)]),c,
            'top','dark',sides=10,steps=3,
            highlight=detail)

    # Fine overlays follow the direction of the bob, turning in over the collar.
    for i,(a,swirl,h,t,y) in enumerate([
            (116,-1,1362,1276,115),(147,9,1355,1274,108),
            (172,9,1344,1286,110),(201,-2,1347,1282,113),
            (233,-4,1355,1270,106)]):
        _lock('Overleaf.%02d'%i,polar([
            (a-1,114,h,4,2,3),(a,120,h-19,7,3,5),
            (a+swirl*.21,119,h*.46+t*.54,6.4,3,8),
            (a+swirl*.52,(119+y)*.5,h*.21+t*.79,4.1,2.1,16),
            (a+swirl,y,t,.18,.16,22)]),c,'base','dark',sides=8)
    for i,(a,swirl,t,y) in enumerate([
            (129,-9,1257,103),(156,-5,1234,78),(175,-3,1224,82),
            (201,-12,1229,83),(223,7,1252,99)]):
        _lock('Underleaf.%02d'%i,polar([
            (a,107,1327,6,3,4),(a+1,114,1298,10,4,-2),
            (a+swirl*.14,(y+226)/3,1298*.54+t*.46,9.2,3.5,8),
            (a+swirl*.49,(y+109)/2,1298*.25+t*.75,4.9,2.5,11),
            (a+swirl,y,t,.19,.15,18)]),c,'dark','well',sides=8)
