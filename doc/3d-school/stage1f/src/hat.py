"""School wizard hat, 1F. Retains the 1E felt, trim, seals and tassel topology.

The hollow crown, brim and welt are a single closed felt shell. The dyed
chevron band, fasteners and yellow tassel each retain independent topology.
"""
from math import pi, sin, cos, sqrt, radians
from common import mat, mesh, ball


def _palette():
    colors = {
        "felt":    ("#624951", .88), "fold":   ("#503842", .8),
        "under":   ("#54445F", .46), "cavity": ("#403243", .55),
        "piping":  ("#F8C568", .45), "gold":   ("#E9A554", .4),
        "shine":   ("#FFE598", .24), "dull":   ("#C87B47", .62),
        "leather": ("#B74040", .56), "shadow": ("#84343A", .67),
        "line":    ("#532B36", .46), "cap":    ("#E69950", .48),
        "inlay":   ("#EFAE56", .40), "rim":    ("#C95049", .5),
        "wheat":   ("#F6BF5E", .50), "flame":  ("#EFE875", .48),
        "ochre":   ("#DB974A", .55),
    }
    return {k: mat('Hat • '+k, color, s) for k,(color,s) in colors.items()}


def _ramp(z,lo,hi):
    u=max(0.,min(1.,(z-lo)/(hi-lo)))
    return u*u*(3-2*u)


def _profile(v):
    # Register the top of the cone to both orthographic side views.
    # Apply a common smooth field to all decoration, not view-based shifts.
    x,y,z=v
    # The front welt is outside this field, including the shorter A2 fit.
    weight=1-_ramp(-y,165,212)
    lean=weight*(31*_ramp(z,1435,1560) + 23*_ramp(z,1583,1640))
    lean*=1-.62*_ramp(y,125,184)
    y=y*(1-.332*_ramp(z,1542,1648)*_ramp(y,-75,0))+lean
    # Keep both flame ends within the plan view of the rear brim.
    y-=9*_ramp(y,148,202)*_ramp(z,1380,1420)
    grow=weight*.044*_ramp(z,1418,1500)*(1-_ramp(z,1550,1590))
    x=x*(1+grow*(1-_ramp(abs(x),110,160)))
    narrow=.36*_ramp(z,1552,1644)*_ramp(y,-38,0)
    x=x*(1-narrow*(1-_ramp(x,-20,12)))
    return x,y,z


def _loft(name, rows, spans, mats, caps=None, loop=False):
    """Join a sequence of periodic cross-sections; index colors by span."""
    n = len(rows[0])
    coords=[_profile(p) for row in rows for p in row]
    fs, ids = [], []
    colors = list(dict.fromkeys(spans+list(caps or [])))
    assert len(spans)==len(rows)-(0 if loop else 1)
    for i, color in enumerate(spans):
        a, b = i*n, ((i+1)%len(rows))*n
        for j in range(n):
            k=(j+1)%n
            fs.append((a+j, a+k, b+k, b+j))
            ids.append(colors.index(color))
    if caps:
        for h,ic in enumerate(caps):
            row=rows[-1 if h else 0]
            center=tuple(sum(p[k] for p in row)/n for k in range(3))
            nd=len(coords)
            coords.append(_profile(center))
            start=(len(rows)-1)*n if h else 0
            for j in range(n):
                a,b=start+j,start+(j+1)%n
                fs.append((a,b,nd) if h else (b,a,nd))
                ids.append(colors.index(ic))
    return mesh('Hat • '+name,coords,fs,[mats[k] for k in colors],mids=ids)


def _wall(a,u,off=0):
    """Crown coordinate chart, shared with the buckles and band."""
    x,c = sin(a),cos(a)
    r = 142 - 39*u - 10*u*u + off
    return (r*x,-(r+9+7*c)*c,1415+135*u+40*c)


def _bend_sections(angles):
    # Two control curves define the outside and inside of the folded tip
    # in its diagonal plane. Width and roll are independent of the bend.
    profile=[
        (-72,1603, 84,1542,81,21),
        (-56,1612, 82,1548,74,16),
        (-34,1621, 83,1553,67,12),
        (-14,1629, 88,1556,60,10),
        (  6,1636, 97,1556,54, 7),
        ( 24,1640,110,1552,49, 4),
        ( 44,1638,122,1547,45, 2),
        ( 80,1628,133,1542,43, 1),
        (118,1615,145,1539,40, 0),
        (150,1604,157,1536,36, 0),
        (175,1594,171,1532,30, 0),
        (194,1585,184,1526,25, 0),
        (208,1573,197,1521,21, 0),
        (223,1550,212,1516,15, 0),
        (237,1526,230,1509, 9, 0),
        (245,1512,241,1504, 5, 0),
        (251,1503,248,1500, 2, 0),
    ]
    # A points towards the character's rear right. B points to front right.
    ux,uy=-.675,sqrt(1-.675**2)
    axial=[(sin(a)*ux-cos(a)*uy,-sin(a)*uy-cos(a)*ux) for a in angles]
    out=[]
    # Re-space the ring's points to follow a cloth fold. Both the
    # shadow border and the inside pinch use this common edge loop.
    bends=(-.17,-.39,-.66,-.45,-.07,.26,.43,.51,.48,.42,.23,.13,-.04,-.25,-.42,-.51,-.45)
    for i,(dm,zm,dp,zp,w,roll) in enumerate(profile):
        row=[]
        for k,(q0,r0) in enumerate(axial):
            offset=bends[i]*r0
            q=q0*cos(offset)-r0*sin(offset)
            r=r0*cos(offset)+q0*sin(offset)
            u=(q+1)/2
            d=dm+(dp-dm)*u
            z=zm+(zp-zm)*u+roll*r
            # A subtle pinch on the inside of the turn.
            if 1<=i<=11:
                z+=6*r*r*max(0,q)*sin((i-1)*pi/10)
            pinch=1-.11*max(0,1-abs(abs(k-59)-15)/5)*_ramp(i,0,4)*(1-_ramp(i,7,11))
            row.append((ux*d-uy*w*r*pinch,uy*d+ux*w*r*pinch,z))
        out.append(row)
    offset=max(z for row in out for x,y,z in row)-1640
    return [[(x,y,z-offset) for x,y,z in row] for row in out]


def _felt(width,depth,front_lift,mats):
    angles=[i*2*pi/96 for i in range(96)]
    rows=[]
    spans=[]
    def push(row,shade):
        if rows:
            spans.append(shade)
        rows.append(row)
    # Closed, recessed lining. No duplicate, opposite-facing polygons.
    for rad,z,dy in [
        (12,1540, 0),(62,1531, 6),(91,1503,21),
        (111,1475,32),(122,1441,37),(129,1415,40),
        (130,1409,40),(132,1407,40),(136,1407,40)
    ]:
        push([(rad*sin(a),-(rad+10+6*cos(a))*cos(a),
               z+dy*cos(a)) for a in angles], 'cavity')

    # Local front, wing and rear elevations use separate constraints.
    # A2 keeps the rear extent fixed; only the forward projection varies.
    def brim(a,t,inset,h):
        s,c=sin(a),cos(a)
        x0,y0,z0=_wall(a,0.0)
        x1=(.5*width-inset)*s
        y1=-(277 + (depth-554)*max(c,0)**2-inset)*c
        if c>=0:
            fx=((s*s+.0016)**.548-.0016**.548)/(1.0016**.548-.0016**.548)
            # Raise the front quarters as well as the central arch. A single
            # centre-only lift still puts the gold hem in front of the far eye.
            z1=1365 + (33+front_lift)*(1-fx) + 35*(1-abs(s)**8) + 5*c
        else:
            z1=1365 - 41*abs(c)**1.65+5*c
        # A gentle, radial concavity under the raised front brim.
        z=(1-t)*z0+t*z1 + (8*s*s+4*c)*sin(pi*t)+h
        return (x0*(1-t)+x1*t,y0*(1-t)+y1*t,z)
    for t,off,h,col in [
        (0,0,-8,'cavity'),(.12,0,-7,'under'),(.33,0,-6,'under'),
        (.63,0,-6,'under'),(.88,0,-5,'under'),(1,6,-4,'under'),
        (1,2.0,-4,'dull'),(1,.3,-3,'piping'),(1,0,0,'piping'),
        (1,.6,2.5,'piping'),(1,2.2,4,'shine'),(1,6,4.3,'piping'),
        (.92,0,4.2,'felt'),(.73,0,4,'felt'),(.52,0,4,'felt'),
        (.32,0,4,'felt'),(.17,0,4,'felt'),(.06,0,4,'felt'),
        (.02,0,4.5,'fold')
    ]:
        push([brim(a,t,off,h) for a in angles],col)
    for u in [.042,.07,.11,.23,.32,.45,.54,.62,.70,.78,.86,.94,1.02,1.1]:
        push([_wall(a,u) for a in angles],'fold' if u<=.07 else 'felt')
    start=len(rows)
    for row in _bend_sections(angles):
        push(row,'felt')
    ob=_loft('Hollow crown & gold edged brim',rows,spans,mats,('cavity','felt'))
    shade=ob.data.materials.find(mats['fold'].name)
    for i in range(2,15):
        for k in range(44,74):
            ob.data.polygons[(start+i)*len(angles)+k].material_index=shade
    ob['brim_width_mm']=width
    ob['brim_depth_mm']=depth
    ob['front_lift_mm']=front_lift


def _band(mats):
    # Crimson zigzag is woven into the radial surface. No intersecting
    # decals or overlapping strips, even where the chevrons turn.
    columns=[]
    for i in range(110):
        a=2*pi*i/110
        wave=min(i%10,10-i%10)/5
        base=8+6*wave
        mid=9+26*wave
        section=[
            (0,-.7),(0,1.5),(.7,3.2),(1.7,4.1),(4.2,4.1),
            (5.2,3.0),(mid-3.6,3.0),(mid-2.4,4.5),
            (mid+2.4,4.5),(mid+3.6,3.0),
            (38.8,3.0),(39.8,4.1),(42.3,4.1),(43.3,3.2),
            (44,1.5),(44,-.7)
        ]
        columns.append([_wall(a,(base+h)/135,off) for h,off in section])
    cols=['line','line','shadow','leather','shadow','gold','shadow',
          'leather','shadow','gold','shadow','leather','shadow','line','line','line']
    _loft('Chevron ribbon',list(zip(*columns)),cols,mats,loop=True)


def _buttons(mats):
    for sign,lr in [(-1,'R'),(1,'L')]:
        a0=.643*sign
        def badge(x,z,radial):
            # Counter-shear on a tapered surface so the two embroidered
            # seals stay nearly round without leaving the crown in profile.
            a=a0 + x*.00965*(1+.003*z)+sign*(.001*z+.00001*x*x)
            return _wall(a,.778+z/141+sign*.0012*x,radial)
        # Rigid domed discs embedded slightly into the crown shell.
        ring=[(9,-1),(40,-1),(41,1.5),(41,4.1),(39.9,5.5),(37,6),
              (35.5,5),(34.2,5.5),(32,6.6),(20,7.8),(8,8.2)]
        rows=[[badge(r*cos(t*pi/20),r*sin(t*pi/20),h) for t in range(40)] for r,h in ring]
        cols=['line','line','shadow','rim','rim','line',
              'shadow','leather','leather','leather']
        _loft('Seal.'+lr,rows,cols,mats,('line','leather'))
        for d in (-1,1):
            # Rounded gold inlays with enough longitudinal loops to follow
            # the compound curvature all the way to the middle of each X.
            rows=[]
            ends=[(-35.8,.18),(-35.2,.6),(-34,.90),(-32,1)]
            for l,f in ends+[(4*j,1) for j in range(-7,8)]+[(-l,f) for l,f in reversed(ends)]:
                row=[]
                for j in range(12):
                    w=4.05*f*cos(j*pi/6)
                    offset=8.05-.00142*l*l+(.32 if d==1 else 0)+2.65*f*sin(j*pi/6)
                    row.append(badge((l-d*w)/sqrt(2),(w+d*l)/sqrt(2),offset))
                rows.append(row)
            bar=_loft('Cross.'+lr+('.A' if d<0 else '.B'),rows,
                      ['inlay']*(len(rows)-1),mats,('dull','dull'))
            bar.data.materials.append(mats['line'])
            for i,p in enumerate(bar.data.polygons):
                if i<12*(len(rows)-1) and i%12 in (0,5,6,11):
                    p.material_index=2


def _tassel(mats):
    # A pair of soft curved flame lobes. Narrowest rings remain closed.
    lobes=[
        [(-168,185,1506,2),(-169,186,1502,7),(-171,189,1497,12),
         (-174,192,1489,15.5),(-178,196,1480,17.5),(-182,199,1470,16.8),
         (-187,203,1461,14),(-190,206,1449,10),(-192,209,1436,5),
         (-193,211,1425,.4)],
        [(-171,185,1503,1),(-175,188,1499,4),(-180,192,1493,6.0),
         (-186,194,1486,7.8),(-193,197,1477,8),(-198,199,1468,7.4),
         (-203,202,1459,5.4),(-205,204,1448,2.5),(-206,205,1440,.4)]
    ]
    for idx,ps in enumerate(lobes):
        # Around the downward path use clockwise winding.
        rows=[]
        for k,(x,y,z,r) in enumerate(ps):
            # Uneven junction of the ochre and pale yellow fibres.
            t=max(0., min(1.,(k-1)/3,(len(ps)-1-k)/2))*(.36 if idx else 1.)
            rows.append([(x+r*cos(j*pi/10),y-r*.92*sin(j*pi/10),
                        z+t*(4.5*cos(3*j*pi/10+.45)+1.75*sin(5*j*pi/10)))
                         for j in range(20)])
        colors=['ochre','cap','cap','wheat']+['flame']*(len(rows)-5)
        _loft('Tassel '+str(idx+1),rows,colors,mats,('ochre','flame'))
    ball('Hat • Loop',_profile((-168.6,184.7,1504.7)),(5.4,5.4,5.5),mats['dull'],16,10)


def build(width=625.0,depth=590.0,front_lift=15.,tilt=3.4,setback=2.0):
    """Rotate the entire assembled hat about an X axis through the headband."""
    import bpy
    before=set(bpy.data.objects)
    mats=_palette()
    _felt(width,depth,front_lift,mats)
    _band(mats)
    _buttons(mats)
    _tassel(mats)

    objects=set(bpy.data.objects)-before
    a=radians(tilt)
    def seat(v):
        x,y,z=v.co*1000
        return x,y*cos(a)+(z-1425)*sin(a)+setback,1425+(z-1425)*cos(a)-y*sin(a)
    # Preserve the 1640 mm overall height by solving the vertical seat after tilt.
    lift=1640-max(seat(v)[2] for ob in objects for v in ob.data.vertices)
    for ob in objects:
        for v in ob.data.vertices:
            x,y,z=seat(v)
            v.co=x*.001,y*.001,(z+lift)*.001
        ob.data.update()
        ob['seat_tilt_deg']=tilt
        ob['seat_setback_mm']=setback
        ob['seat_lift_mm']=lift
