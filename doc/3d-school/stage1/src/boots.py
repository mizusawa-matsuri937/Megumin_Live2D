"""School boots. Coordinates in mm, +Z up, -Y forward, character right at -X.

Both the vamp and the rolled cuff are surfaces of the same sewn upper. The
station loops continue across the welt, around the folded lip, and into the
leg socket. Paired outsole vertices bridge the instep without a flat fan.
"""

from math import sin, cos, pi, copysign, hypot

from mathutils import Vector
from mathutils.bvhtree import BVHTree
from common import mat, mesh, tube, ball


_N = 40
_HALF = _N // 2
_THETA = tuple(i * 2 * pi / _N for i in range(_N))

# Width around the last from the front centre to heel. An oblong, slightly
# asymmetrical toe transitions into a relieved arch and rounded heel.
_LAST = (0, .24, .469, .68, .86, .95, 1., .987, .925, .815, .73,
         .686, .675, .697, .714, .695, .634, .54, .403, .229, 0)
_LIFT = (6., 5.6, 4.6, 3.35, 1.55, .3, 0., 0., 0., .65, 3.1,
         7.15, 11.1, 14.1, 15.65, 16., 16., 16., 16., 16., 16.)


def _pal():
    return [
        mat('Boot | calf leather', '#71553F', .87),
        mat('Boot | turned cuff', '#836548', .89),
        mat('Boot | fold return', '#533D2D', .83, .69),
        mat('Boot | insole', '#39291F', .73),
        mat('Boot | outsole', '#423125', .65),
        mat('Boot | welt', '#543A2C', .75, .75),
        mat('Boot | piping', '#3A271E', .62, .57),
        mat('Boot | heel counter', '#6C503B', .84, .79),
        mat('Boot | leather rim light', '#967553', .65, .15),
        mat('Boot | ankle crease', '#674B35', .81, .21),
        mat('Boot | espresso bow', '#32241D', .61, .88),
        mat('Boot | bow folds', '#493327', .74, .44),
        mat('Boot | buffed leather', '#86664B', .68, .14),
    ]


def _shoe(side, label, palette):
    cx = side * 90.
    vs, fs, ms = [], [], []
    rows = {}
    def face(poly, shade):
        fs.append(poly)
        ms.append(shade)

    def row(name, seq, material):
        base = len(vs)
        rows[name] = base
        vs.extend((x + cx, y, z) for x, y, z in seq)
        assert len(vs)-base == _N
        if base == 0:
            # Longitudinal arch strips on the sole, wound downwards.
            face((0, _N-1, 1), 4)
            for j in range(1, _HALF-1):
                face((j, _N-j, _N-j-1, j+1), 4)
            face((_HALF-1, _HALF+1, _HALF), 4)
        else:
            for j in range(_N):
                k = (j+1) % _N
                index = material(j) if callable(material) else material
                face((base-_N+j, base-_N+k, base+k, base+j), index)

    def last(rx, front, back, z, lift, blend=1.):
        for i, theta in enumerate(_THETA):
            j = min(i, _N-i)
            width = copysign(_LAST[j], sin(theta))
            # Curve the inner edge inwards; the generous outside half carries
            # the ball of the foot. Keep the centre almost straight in front.
            mid = (cos(theta)+1)*.5
            bias = side * (1.4*sin(pi*mid)**2 - 2.3*mid**4)
            x = rx * (sin(theta)+(width-sin(theta))*blend) + bias*blend
            yield (x, back-(front+back)*mid, z+lift*_LIFT[j])

    # Main contact patch at z=0. The strip marked "welt" is the narrow
    # change of leather between the rubber outsole and the toe box.
    for name, spec, palette_index in [
        ('tread',   (31.9,135.,45.,0.,1.),4),
        ('bevel',   (35.8,137.,46.,1.45,1.),4),
        ('outer',   (37.6,138.,47.,4.6,1.),4),
        ('sole',    (37.9,138.,47.,9.,1.),4),
        ('welt',    (38.2,138.4,47.3,10.5,1.),5),
        ('stitch',  (38.3,138.5,47.5,11.4,1.),6),
        ('weltTop', (37.7,137.7,47.,13.2,1.),5),
        ('vampBase',(36.8,136.9,46.4,14.,1.),2),
        ('vamp',    (37.5,136.8,46.8,18.6,.91,.995),7),
        ('toe',     (37.7,135.4,47.,30.,.69,.98),0),
        ('toeRise', (36.1,132.,47.,40.,.54,.94),0),
        ('round',   (34.45,126.5,46.,47.,.4,.9),0),
        ('toeCap',  (32.3,112.,45.,52.3,.3,.8),0),
        ('instep',  (30.45,92.,44.,61.,.23,.66),0),
        ('ridge',   (28.8,75.,43.,73.,.13,.45),0),
        ('ankle',   (27.2,60.,41.,87.,0.,.25),0),
        ('ankle2',  (26.,51.,40.,99.,0.,.14),0),
    ]:
        if name=='toe':
            # A subtle, curved glint is part of the toe leather, rather than
            # a detached bright decal that can pop out at grazing angles.
            top=list(last(*spec))
            base=list(last(37.5,136.8,46.8,18.6,.91,.995))
            bands=([],[])
            for i,(a,b) in enumerate(zip(base,top)):
                u=(i if i<=_HALF else i-_N)+side
                delta=max(0.,1.-abs(u/3.)**2)
                t=.245+.66*(1.-delta)
                for j,k in enumerate((t,t+.032+.24*delta)):
                    bands[j].append(tuple(v+(w-v)*k for v,w in zip(a,b)))
            row('glintLower',bands[0],0)
            row('glintUpper',bands[1],lambda j: 12 if abs((j if j<=_HALF else j-_N)+side+.5)<3 else 0)
        row(name, last(*spec), palette_index)

    # Two opposed puckers at the flex line. The ridges travel around the
    # leather, not across a billboard. Darker narrow bands lie in the valleys.
    def crease(profile):
        for i,t in enumerate(_THETA):
            # Front and side folds are deliberately out of phase.
            ridge = 3.65*cos(4*t+.6*side) - side*1.25*sin(2*t)
            gain = .61 + .25 * cos(2*t+.52*side)**2 + .16*sin(t)**2
            front = max(0., cos(t))
            offset, amp, z = (
                (3.1,   .7,   105.+.55*ridge),
                (2.5,  1.95,  110.+ridge),
                (1.1,  -.65,  114.+ridge),
                (1.,    .1,   116.+ridge),
                (.5,   2.35,  121.+1.3*side*sin(2*t)),
                (.25,   .65,  127.-.64*ridge),
                (.15,  -.75,  129.-.69*ridge),
                (.05,  1.65,  134.-.57*ridge),
                (0.,   .15,   142.),
            )[profile]
            rx=24.6+amp*gain
            ry=38.8+amp*gain+offset*front
            yield (rx*sin(t),-ry*cos(t)-offset,z)
    for p in range(9):
        if p==2:
            shade=lambda j: 9 if cos(3*_THETA[j]+.4*side)>.3 else 0
        elif p==6:
            shade=lambda j: 9 if cos(4*_THETA[j]-.46*side)>.4 else 0
        else:
            shade=0
        row('crease'+str(p), crease(p), shade)

    def calf(rx, ry, z, cy=0.):
        return ((rx*sin(t), cy-ry*cos(t), z) for t in _THETA)
    for j,p in enumerate([
        (24.5,38.6,151.),(25.,39.5,169.),(27.,41.5,192.),
        (30.,43.8,214.),(33.,46.,234.),(36.7,47.8,254.),
        (39.3,49.1,268.)
    ]):
        row('calf'+str(j),calf(*p),0)

    def collar(stage):
        for t in _THETA:
            fore = max(cos(t), 0.)
            ang = min(t, 2*pi-t)
            # Lower edge falls toward the front and opens under the knot.
            hem = 289.-12.*fore + 29.*max(0.,1-ang/.355)
            lip = 345.-10.*fore - 20.*max(0.,1-ang/.16)
            rx, ry, z = (
                (41.6,50.,hem-5.8),
                (42.3,50.6,hem-1.8),
                (42.5,50.9,hem+.7),
                (49.,56.,hem+.55),
                (50.6,57.6,hem+.08),
                (51.,58.,hem+1.6),
                (50.5,57.8,hem+4.),
                (47.6,55.,hem+.5*(lip-hem)),
                (47.6,54.3,lip-4.5),
                (47.6,54.4,lip-1.9),
                (47.1,54.,lip-.45),
                (46.2,53.,lip),
                (44.4,51.6,lip-.4),
                (43.9,50.65,lip-1.8),
                (43.7,50.2,lip-4.8),
                (42.5,48.8,296.),
                (40.3,46.9,284.),
                (38.,45.,272.),
                (34.,41.,256.)
            )[stage]
            yield rx*sin(t),-ry*cos(t),z

    for j,idx in enumerate([0,9,2,2,6,6,1,1,1,1,8,8,6,2,3,3,3,3,3]):
        row('collar'+str(j),collar(j),idx)
    # Closing the internal socket below the end of the inserted leg.
    centre = len(vs)
    vs.append((cx,0.,256.))
    for i in range(_N):
        face((centre,centre-_N+i,centre-_N+(i+1)%_N),3)
    boot=mesh('Boot.Leather.'+label,vs,fs,palette,mids=ms)
    boot['description']='Lined turned cuff, integral ankle folds, rounded toe and arched outsole'
    boot['fit_mm']='leg rX 40, rY 44.5 at Z 293..345'

    # Backstay stitch follows the actual changing shaft profile, including
    # the small deviations at the ankle. The fold hides its upper end.
    stitch=[(vs[i+_HALF][0],vs[i+_HALF][1]+.14,vs[i+_HALF][2])
            for n,i in rows.items() if rows['vampBase'] <= i <= rows['collar2']]
    tube('Boot.Backstay.'+label,stitch,.58,palette[2],sides=6)
    # A low heel counter and a curved, swept quarter seam. Sample the real
    # station contours so both lines respect the shape of the last.
    boot.data.calc_loop_triangles()
    tree=BVHTree.FromPolygons(vs,[tuple(q.vertices) for q in boot.data.loop_triangles],
                              all_triangles=True)
    def surface(h,control):
        points=[]
        for y,z in control:
            hit=tree.ray_cast((cx+h*70,y,z),(-h,0,0))[0]
            assert hit is not None
            points.append(hit)
        out=[]
        for i,(a,b) in enumerate(zip(points,points[1:])):
            t0=(b-points[max(0,i-1)])*.5
            t1=(points[min(i+2,len(points)-1)]-a)*.5
            for p in (0,.25,.5,.75):
                x=(a*(2*p**3-3*p**2+1)+b*(3*p**2-2*p**3)
                   +t0*(p**3-2*p**2+p)+t1*(p**3-p**2))
                hit,n,_,_=tree.find_nearest(x)
                out.append(hit+.08*n)
        out.append(points[-1])
        return out
    for h in (-1,1):
        tag=label+('.Outer' if h==side else '.Inner')
        pts=surface(h,[(-6.,28.),(-4.8,42.),(.25,56.),(6.,66.),
                       (14.,76.),(26.5,84.),(36.,88.),(40.65,89.)])
        pts.append(Vector((cx,40.85,89.)))
        tube('Boot.Counter.'+tag,pts,.47,palette[2],sides=6)
        curve=surface(h,[(6.,66.),(-9.,67.),(-25.,72.),(-36.,80.),
                         (-40.,90.),(-38.5,100.),(-39.,105.)])
        tube('Boot.Quarter.'+tag,curve,[.46]*(len(curve)-2)+[.35,.13],
             palette[2],sides=6)


def _heel(side, label, palette):
    # A D-shaped low heel seats slightly inside the curved outsole.
    cx=side*90.
    vs=[];fs=[];ms=[]
    n=24
    for j,(z,span,k) in enumerate([(0.,.925,4),(.95,.966,4),(3.,.984,4),
                                    (13.,1.,4),(15.4,1.015,5),(17.5,1.015,4)]):
        b=len(vs)
        for i in range(n):
            t=i*2*pi/n
            c=cos(t);s=sin(t)
            x=24.5*copysign(abs(s)**(.55 if c>=0 else .96),s)
            y=17. - (23.*c**.64 if c>=0 else 28.6*c)*span
            vs.append((cx+x*span,y,z))
        if j==0:
            fs.append(tuple(reversed(range(n))))
            ms.append(k)
        else:
            for i in range(n):
                f=(i+1)%n
                fs.append((b-n+i,b-n+f,b+f,b+i));ms.append(k)
    fs.append(tuple(range(b,b+n)));ms.append(4)
    obj=mesh('Boot.Heel.'+label,vs,fs,palette,mids=ms)
    obj.data.polygons[0].use_smooth=False
    obj.data.polygons[-1].use_smooth=False


def _ribbon(name,cx,d,controls,palette):
    """Closed strip, bevelled edges and cut ribbon tail. Coordinates x,y,z,width."""
    points=[]
    for i,(a,b) in enumerate(zip(controls,controls[1:])):
        pre=controls[max(i-1,0)]
        post=controls[min(i+2,len(controls)-1)]
        for t in (0,.5):
            points.append(tuple((2*t**3-3*t*t+1)*u + (3*t*t-2*t**3)*v
                            + (t**3-2*t*t+t)*.42*(v-m) + (t**3-t*t)*.42*(n-u)
                            for u,v,m,n in zip(a,b,pre,post)))
    points.append(controls[-1])
    # A broad flat front reads at a distance; beveled side panels catch light.
    profile=((-1.,0.),(-.80,-.94),(.74,-.94),(1.,0.),(.84,.88),(-.82,.88))
    vs=[];fs=[];ms=[];n=len(profile)
    for i,(x,y,z,w) in enumerate(points):
        pre=points[max(i-1,0)];post=points[min(i+1,len(points)-1)]
        dx=d*(post[0]-pre[0]);dz=post[2]-pre[2];length=hypot(dx,dz)
        # Direction cross width defines a consistent outward orientation.
        ex=dz/length;ez=-dx/length
        for u,v in profile:
            vs.append((cx+d*x+ex*u*w*.5,y+v,z+ez*u*w*.5))
        b=n*i
        if i==0:
            fs.append(tuple(reversed(range(n))));ms.append(10)
        else:
            for j in range(n):
                k=(j+1)%n
                fs.append((b-n+j,b-n+k,b+k,b+j));ms.append(11 if j==1 else 10)
    fs.append(tuple(range(b,b+n)));ms.append(10)
    obj=mesh(name,vs,fs,palette,smooth=False,mids=ms)
    obj.data.polygons[0].use_smooth=False


def _bow(side,label,palette):
    cx=side*90.
    for d in [-1,1]:
        tag=label+('.Outer' if d==side else '.Inner')
        shift=1.5*d*side
        # A loop and two independently cut tails, tucked under the knot.
        _ribbon('Boot.Bow.Loop.'+tag,cx,d,[
            (1.9,-62.,309.1,3.5),(7.5,-63.7,306.,4.1),(14.8,-65.,301.,4.4),
            (18.7,-65.5,296.6+shift*.3,4.3),(19.,-64.8,293.6+shift*.34,4.),
            (16.6,-64.,290.+shift*.36,3.75),(13.4,-63.3,290.2+shift*.36,3.7),
            (10.4,-62.8,294.3,3.6),(6.,-62.,301.,3.4),(1.8,-60.,305.,3.35)
        ],palette)
        _ribbon('Boot.Bow.Tail.'+tag,cx,d,[
            (2.,-57.8,306.,3.4),(4.3,-59.,297.,4.3),(6.6,-60.6,285.,5.),
            (8.6,-61.1,273.+shift*.2,5.5),(9.4,-60.,263.+shift,5.8)
        ],palette)
    ball('Boot.Bow.Knot.'+label,(cx,-59.7,307.),(4.35,5.,5.),palette[10],seg=14,rings=9)


def build():
    palette=_pal()
    for s,label in [(-1,'R'),(1,'L')]:
        _shoe(s,label,palette)
        _heel(s,label,palette)
        _bow(s,label,palette)
