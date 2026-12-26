"""Tailored open school coat. Local drafting dimensions in mm.
A saddle at each underarm joins the bell sleeves into a continuous body panel.
The backed fabric and the two shaped diamond inlays are closed solids.
"""
from math import sin, cos, pi, exp, sqrt
from bisect import bisect_right
from mathutils import Vector
from common import mesh, mat

# Height, front edge X, front edge Y, side X, side Y, centre back Y.
# The overhang behind the leg lets both trailing points be seen edge on.
_BODY = (
    (202,212,  96,276,189,282),
    (270,205,  88,274,185,282),
    (320,196,  76,270,180,281),
    (370,185,  59,263,166,271),
    (430,172,  42,251,149,252),
    (495,157,  17,235,125,223),
    (550,149,  -4,222, 96,201),
    (596,143, -26,211, 65,184),
    (645,138, -54,203, 26,168),
    (680,134, -76,194,  5,159),
    (705,128, -86,186,  0,153),
    (760,108, -83,169,  0,139),
    (820, 86, -82,149,  0,117),
    (870, 69, -91,136,  0,104),
    (910, 56, -94,129,  0, 98),
    (950, 45, -89,109,  0, 91),
    (985, 32, -99,115,  0, 91),
    (1020,25,-107,116,  0, 92),
    (1050,24,-117,118,  0, 92),
    (1080,19,-116,118,  0, 92),
)
# Centre, radii, and the opening of the armpit slit.
_SLEEVE = (
    (786,270, 8,56,70,0.0),
    (812,257, 6,57,68,0.0),
    (857,234, 3,56,61,0.0),
    (902,211, 0,50,54,0.0),
    (932,196, 0,46,49,0.0),
    (962,183, 0,44,44,0.0),
    (975,176, 0,49,43,0.0),
    (985,170, 0,55,43,0.0),
    (995,168, 0,53,44,.38),
    (1015,164,0,48,47,.91),
    (1045,155,0,44,49,1.10),
    (1080,143,0,44,48,1.09),
)
# Common level at 985 is the saddle, and is welded by position.
_Z=(202,210,227,245,267,289,310,331,353,375,398,420,444,469,493,519,548,573,
    596,617,639,656,674,688,706,725,745,765,786,795,808,822,837,854,870,
    889,907,922,934,944,955,965,975,985,995,1005,1015,1027,1039,1052,1065,1080)
_F,_B,_S=14,26,28

def back_fraction(j):
    # Closer spacing towards the centre crease without changing the side fit.
    return (j if j<=18 else 18+(j-18)*.5)/22

def interp(table,z):
    i=max(0,min(len(table)-2,bisect_right([p[0] for p in table],z)-1))
    a,b,c,d=table[max(i-1,0)],table[i],table[i+1],table[min(i+2,len(table)-1)]
    h=c[0]-b[0]; t=(z-b[0])/h
    return [v+(w-v)*t*t*(3-2*t)+h*t*(1-t)*((1-t)*(w-u)/(c[0]-a[0])-t*(q-v)/(d[0]-b[0]))
            for u,v,w,q in zip(a[1:],b[1:],c[1:],d[1:])]

def fade(t):
    t=min(1,max(0,t)); return t*t*(3-2*t)

def bell(t,width):return exp(-((t/width)**2))

def bez(a,b,c,d,t):
    s=1-t
    return s*s*s*a+3*s*s*t*b+3*s*t*t*c+t*t*t*d

def sleeve(z,u,side):
    cx,cy,rx,ry,slit=interp(_SLEEVE,z)
    a=slit+(2*pi-2*slit)*u
    ca,sa=cos(a),sin(a)
    # Offset the flared opening in the arm's sloping wrist plane.
    cuff=max(0.,min(1.,(948-z)/162))
    zp=z-cuff*(34*ca+6*sa*sa-2)
    zp-=12*fade((z-1036)/44)*fade((-ca+.2)*1.5)
    # A compressed ridge at the inside of the elbow, a dart running to the cuff.
    f=(3*bell(z-947+11*ca,12)-2.8*bell(z-933+21*ca,10))*bell(ca-.55,.46)
    f+=(-5.4*bell(ca-.18-.0024*(z-848),.23)+1.4*bell(ca-.50,.22))*fade((934-z)/114)
    f+=(-3*bell(ca+.58+.0042*(z-862),.17)+1.6*bell(ca+.80,.23))*bell(z-884,74)
    f+=1.5*sin(a*3+side*.08)*cuff
    f*=fade((985-z)/15)
    return (side*(cx-(rx+f)*ca),cy-(ry+f)*sa,zp)

def point(z,which,t,side):
    # The hem appears as a rising front edge and a shallow rear arc.
    if which=='front':offset=69*t**1.42
    else:offset=69+49*(1-(1-t)**1.68)
    zp=z+max(0,(353-z)/151)*offset
    xa,ya,xs,ys,yb=interp(_BODY,zp)
    seam=sleeve(z,0 if which=='front' else 1,1) if z>985 else (xs,ys,z)
    xs,ys=seam[:2]
    f=fade((z-1000)/80)
    high=fade((z-985)/13)
    if which=='front':
        lower=fade((726-zp)/231)
        dx,dy=xs-xa,ys-ya
        x=xa+dx*bez(0,.52-.18*lower,1-.07*lower-.11*high,1,t)
        y=ya+dy*bez(0,.118+.166*lower,.48+.184*lower+.43*high,1,t)
        # Side-waist tension, kept off the leading edge.
        p=bell(zp-943,50)*(-6.5*bell(t-.55-.005*(zp-943),.092)+3.2*bell(t-.76-.005*(zp-943),.125))
        p+=bell(zp-842,171)*(-3.5*bell(t-.78-.001*(zp-842),.11)+1.2*bell(t-.63,.08))
        p+=-3.8*bell(t-.12,.070)*bell(zp-495,231)
        p*=sin(pi*t)*fade((985-z)/30)
        x+=p*sin(pi*.5*t); y-=p*cos(pi*.5*t)
        zp+=f*(9-9*t)
    else:
        x=xs*bez(1,1-.19*high,.55,0,t)
        y=ys+(yb-ys)*bez(0,.57-.51*high,1,1,t)
        # Two long darts and a restrained inverted chevron between them.
        p=bell(zp-560,290)*(-10*bell(t-.30-.00019*(zp-450),.07)
                            +4.8*bell(t-.41-.00017*(zp-450),.125))
        # Ease the side dart to zero at the hem so the edge never doubles back.
        p+=(-9*bell(t-.083,.044)+4*bell(t-.143,.049))*bell(zp-343,245)*fade((z-202)/60)
        p+=-9*bell(zp-441-40*(sqrt(1+(x/21)**2)-1),32)*bell(x,73)
        p+=5*bell(zp-520,97)*bell(x,64)
        p+=bell(zp-920,50)*(-4.6*bell(zp-901-.003*x*x,15)+2.1*bell(zp-919-.003*x*x,15))
        p*=fade(t*18)*fade((985-z)/26)
        x+=p*cos(pi*.5*t);y+=p*sin(pi*.5*t)
        zp-=f*(40*fade(t*1.55))
    return side*x,y,zp

def close_skin(vs,fs,outer_mids,lining_mids,offset):
    """Close the lining along the neck, cuffs, centre opening and hem."""
    edges={};n=len(vs)
    normals=[Vector((0.,0.,0.)) for _ in vs]
    for face in fs:
        a,b,c=[vs[i] for i in face[:3]]
        nor=(b-a).cross(c-a).normalized()
        for i,j in zip(face,face[1:]+face[:1]):
            normals[i]+=nor
            if (j,i) in edges:del edges[j,i]
            else:edges[i,j]=True
    vs.extend(vs[i]-offset*normals[i].normalized() for i in range(n))
    fs.extend([tuple(n+i for i in reversed(face)) for face in fs])
    fs.extend((j,i,i+n,j+n) for i,j in edges)
    return outer_mids+lining_mids+[2]*len(edges)

def cut(uv,clip):
    """Convex clipping with 3-D positions carried along each pattern edge."""
    poly=uv
    for (x,y),(X,Y) in zip(clip,clip[1:]+clip[:1]):
        res=[]
        for (u,v,p),(s,t,q) in zip(poly,poly[1:]+poly[:1]):
            a=(X-x)*(v-y)-(Y-y)*(u-x)
            b=(X-x)*(t-y)-(Y-y)*(s-x)
            if a>=0:res.append((u,v,p))
            if (a<0)!=(b<0):
                k=a/(a-b);res.append((u+k*(s-u),v+k*(t-v),p+(q-p)*k))
        poly=res
    return [p for u,v,p in poly]

def diamonds(polys,side):
    # s and vertical height. The skived leather patch is clipped to the precise
    # triangles it is sewn onto, not placed in a tangent plane.
    border=[(.5463,267.55),(.8892,383.18),(.5682,492.95),(.1618,359.83)]
    off=Vector((side*.71,-.704,0))
    vs=[];fs=[];weld={}
    for pts in polys:
        ring=[]
        for p in cut(pts,border):
            key=tuple(round(c,3) for c in p)
            if key not in weld:
                weld[key]=len(vs);vs.append(p+off*1.75)
            if weld[key] not in ring:ring.append(weld[key])
        if len(ring)>2:fs.append(tuple(ring))
    m=len(vs);edges={}
    for face in fs:
        for a,b in zip(face,face[1:]+face[:1]):
            if (b,a) in edges:del edges[b,a]
            else:edges[a,b]=True
    vs.extend([p-off*1.38 for p in vs])
    count=len(fs)
    fs.extend([tuple(i+m for i in reversed(face)) for face in fs])
    fs.extend((j,i,i+m,j+m) for i,j in edges)
    ink=mat('Coat / Diamond bevel','#632F25',.37,.83)
    obj=mesh('Coat_Diamond.'+('L' if side>0 else 'R'),vs,fs,
             [mat('Coat / Marigold','#F3843A',.60,.84),ink],
             mids=[0]*count+[1]*(len(fs)-count))
    for p in list(obj.data.polygons)[count:]:p.use_smooth=False

def fair_underarms(vs,faces):
    links={}
    for f in faces:
        for i,j in zip(f,f[1:]+f[:1]):
            links.setdefault(i,set()).add(j)
            links.setdefault(j,set()).add(i)
    w={i:.52*fade(1-((abs(p.x)-115)**2+(p.z-985)**2+p.y*p.y)**.5/59) for i,p in enumerate(vs) if abs(p.z-985)<59 and abs(p.y)<59}
    for _ in range(5):
        new={}
        for i,a in w.items():
            if a<.01:continue
            near=links[i]
            avg=sum((vs[j] for j in near),Vector())/len(near)
            new[i]=vs[i].lerp(avg,a)
        for i,p in new.items():vs[i]=p

def cut_fold_colors(vs,faces,mids,panels):
    """Assign folds on the surface itself. Split only edges crossed by a crease."""
    # The line separating light and shade follows the garment's 3-D topology.
    # Its intersections are shared across neighbouring triangles and the hem.
    def fold(p,panel):
        x,y,z=p
        a=abs(x)
        # Keep sleeve shadows on the sleeve, even when its projection crosses
        # the silhouette of the coat. Taper into the inner elbow seam.
        if panel=='sleeve':
            return 225+(784-z)*.356+.045*y-a-.88*max(0,z-959)
        if panel=='back':
            # Fabric tension above the waist, the centre pleat and the hem.
            waist=min(904+.0028*a*a-z,z-862-.36*a,72-a)
            yoke=z-928-.0039*a*a
            tip=min(z-429-3.83*a-.012*a*a,559+1.49*a+.005*a*a-z,606-z+.15*a)
            side=min(164+.248*(559-z)-a,a-162-.024*(559-z),559-z)
            return max(tip,side,waist,yoke)
        return -30
    n=len(vs)//2
    scalars=[]
    for i,p in enumerate(vs):
        if i<n:
            v=fold(p,panels[i])
        elif p.y>218 and p.z<538:
            v=402-1.58*abs(p.x)-p.z
        else:v=-30
        scalars.append(v if abs(v)>.001 else .001)
    edges={};newfaces=[];newmids=[]
    def insert(i,j):
        key=min(i,j),max(i,j)
        if key not in edges:
            m=scalars[i]/(scalars[i]-scalars[j])
            edges[key]=len(vs)
            vs.append(vs[i].lerp(vs[j],min(.965,max(.035,m))))
        return edges[key]
    def split(f,mi):
        alt=5 if mi==0 else 3 if mi==1 else mi
        mask=[scalars[j]>0 for j in f]
        if (all(mask) or not any(mask)):
            newfaces.append(f);newmids.append(alt if mask[0] else mi)
            return
        if len(f)>3:
            a,b,c,d=f
            if (vs[a]-vs[c]).length<(vs[b]-vs[d]).length:
                split((a,b,c),mi);split((a,c,d),mi)
            else:
                split((a,b,d),mi);split((b,c,d),mi)
            return
        rings=([],[])
        for i,j in zip(f,f[1:]+f[:1]):
            rings[scalars[i]>0].append(i)
            if scalars[i]*scalars[j]<0:
                v=insert(i,j)
                for r in rings:r.append(v)
        for ring,color in zip(rings,(mi,alt)):
            newfaces.append(tuple(ring));newmids.append(color)
    for f,mi in zip(faces,mids):split(f,mi)
    return newfaces,newmids

def build():
    mats=[mat('Coat / Charcoal wool','#4F494D',.99,.88),
          mat('Coat / Crimson satin','#983B41',.9,.84),
          mat('Coat / Facing','#302637',.9,.86),
          mat('Coat / Rear lining shadow','#772D38',.9,.6),
          mat('Coat / Under sleeve','#342D39',.9,.58),
          mat('Coat / Fold','#443D46',.895,.8)]
    vs=[];faces=[];outer=[];inside=[];weld={};panels={}
    def vert(p):
        key=tuple(round(x,4) for x in p)
        if key not in weld:
            weld[key]=len(vs);vs.append(Vector(p))
        return weld[key]
    for side in (-1,1):
        patch=[]
        for part,n in [('front',_F),('back',_B),('sleeve',_S)]:
            rows=[z for z in _Z if part!='sleeve' or z>=786]
            lower=None
            for z in rows:
                upper=[vert(sleeve(z,j/n,side) if part=='sleeve' else
                            point(z,part,back_fraction(j) if part=='back' else j/n,side)) for j in range(n+1)]
                for i in upper:panels[i]=part
                if lower is not None:
                    for j in range(n):
                        a,b,c,d=lower[j],lower[j+1],upper[j+1],upper[j]
                        split=part=='front' and 240<z<534
                        for f in ([(a,b,c),(a,c,d)] if split else [(a,b,c,d)]):
                            if side<0:f=tuple(reversed(f))
                            faces.append(f)
                            if split:
                                patch.append([((j+(i==b or i==c))/n,float(vs[i].z),vs[i]) for i in f])
                            outer.append(0)
                            inside.append(4 if part=='sleeve' else 3 if part=='back' and back_fraction(j)<.38 else 1)
                lower=upper
        diamonds(patch,side)
    fair_underarms(vs,faces)
    mids=close_skin(vs,faces,outer,inside,2.65)
    faces,mids=cut_fold_colors(vs,faces,mids,panels)
    obj=mesh('Coat_WoolAndLining',vs,faces,mats,mids=mids)
    for i,mi in enumerate(mids):
        if mi==2:obj.data.polygons[i].use_smooth=False
    obj['underarm']='Connected sleeve saddles • left and right'
    obj['reference']='01 • asymmetric front point and back lining hem'
