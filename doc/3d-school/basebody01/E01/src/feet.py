"""E01 · all-quad A-pose foot inserts. Coordinates below use 0.001 BU.
+X forward, temporary +Y lateral; return values are world BU.
The first 24 vertices are the only open loop, ordered front to outside.
"""
from math import sin, cos, exp, tau
import numpy as np

# Longitudinal contours, from shin over instep to metatarsals.
# fx,fz (dorsum)  sx,sz (side)  bx,bz (heel/plantar)  outer,inner widths
FORM=[
 (40,120,   20,120,     0,120,    15.4,15.4),
 (38.7,105, 19.5,105,  0.3,105,  14.6,14.5),
 (37.4,93,  19.1,93,   0.4,93,   13.7,13.5),
 (36.8,84,  18.9,84,   0.7,84,   13.1,13.1),
 (36.4,76,  18.7,76,   0.9,76,   12.7,12.9),
 (36.8,70,  18.6,69,   0.4,68,   12.9,13.3),
 (37.8,65,  18.6,63.4,-0.8,62,   13.3,13.8),
 (39.3,61,  18.7,59.3,-2.2,56.8, 13.7,14.0),
 (41.1,58,  19,55.3,  -4.2,51.5, 14.2,14.3),
 (43.4,55.4,19.4,51.8,-6.2,46,   14.8,14.6),
 (46,52.9,  20,48.3,  -7.6,40.4, 15.2,14.8),
 (48.4,50.8,20.8,45.1,-8,34.8,   15.6,15.1),
 (50.5,49,  21.8,42.1,-7.3,29.2, 16.0,15.4),
 (52.4,47.5,23,39,    -5.3,24.4, 16.4,15.4),
 (54.2,46,  24.3,36.3,-2.1,21.1, 16.8,15.3),
 (56.2,44.5,26,34,     2.3,19,   17.2,15.0),
 (58.3,43,  28.8,32,   8,18,     17.7,14.5),
 (60.6,41.4,32.4,30.8,14,18,     18.1,13.9),
 (62.8,40,  37.1,30,  19.8,18,   18.8,13.5),
 (65,38.8,  43,29.1,  25.5,18.4, 19.8,14.7),
 (67.2,37.6,49.2,28.4,32,19.7,   20.8,16.4),
 (69.3,36.5,54.4,27.7,39,21.3,   21.9,18.6),
 (71.4,35.4,59.6,27.1,46.5,21.5, 22.8,20.8),
 (73.6,34.4,64.5,26.5,53.7,19.7, 23.4,22.5),
 (75.9,33.2,69.4,25.9,60.7,18.4, 23.6,23.7),
 (78.4,32,  74.1,25.2,67,18,     23.3,24),
 (80.4,31.3,78.4,24.6,73,18.2,   22.8,23.8)
]

# Interdigital contour: ten sectors dorsally, ten on the sole, two each side.
# x, transverse distance, dorsal z, plantar z
WEB=np.array([
 (81.5,-21.0,27.0,21.6),
 (83.5,-15.7,30.3,19.7),
 (84.3,-9.8,28.9,20.9),
 (84.5,-5.0,30.3,20.1),
 (83.2,-0.5,28.9,21.1),
 (81.3,3.7,30.1,20.4),
 (79.5,7.8,28.3,21.3),
 (77.5,11.6,29.0,20.6),
 (75.7,15.3,27.2,21.7),
 (73.5,18.9,27.8,21.0),
 (72.1,21.5,26.1,22.0)
])
# Distal tufts (x, y), half width, height of pad profile
TOES=[(101.35,-11.95,6.18,11.05),(100.3,-1.55,4.59,10.15),
      (96.65,6.43,4.14,9.68),(91.45,13.56,3.75,8.87),(85.62,19.22,3.39,8.0)]
# Course (arc coordinate), half-width multiplier, height multiplier,
# pad offset, phalangeal bend along the transverse direction
PADS=[(.084,.974,.95,1.52,.05),(.19,.961,.96,1.37,.12),
      (.32,.959,.98,1.18,.23),(.43,.971,1.01,1.04,.325),
      (.54,.935,.969,.94,.444),(.64,.952,.957,.52,.57),
      (.74,.978,.979,.14,.688),(.815,.965,.956,.05,.775),
      (.886,.892,.869,.21,.852),(.945,.718,.692,.81,.920),
      (.986,.436,.414,2.14,.965)]

def _g(x,r):
    return exp(-.5*(x/r)**2)

def _web():
    r=np.zeros((24,3))
    for i,(x,y,hi,lo) in enumerate(WEB):
        r[(19+i)%24] = x,y,hi
        r[17-i] = x,y,lo
    r[6]=71.6,22.8,24.0
    r[18]=81.0,-22.7,24.4
    return r

def _loft(k):
    fx,fz,sx,sz,bx,bz,ro,ri=FORM[k]
    r=[]
    for i in range(24):
        t=tau*i/24
        a,b=cos(t),sin(t)
        x=sx+((fx-sx)*a if a>=0 else (sx-bx)*a)
        z=sz+((fz-sz)*a if a>=0 else (sz-bz)*a)
        y=(ro if b>0 else ri)*b
        # Slim Achilles and anterior ridge above the ankle.
        shaft=min(1,max(0,(120-z)/22))*_g(z-81,19)
        y*=1+min(a,0)*.24*shaft
        x+=.71*max(0,a)**15*shaft
        # Higher, more anterior medial malleolus. Low lateral malleolus.
        if b>0:
            y+=2.56*_g(x-14,5.7)*_g(z-51,4.8)*b
        else:
            y-=2.10*_g(x-21.8,6)*_g(z-57.5,4.2)*(-b)
        # Arch is most pronounced medially. Lateral border runs closer to ground.
        if a<0 and k>=8:
            z+=5.70*_g(x-41,10.6)*_g(b+.58,.41)*(-a)
            z-=3.20*_g(x-42,11.4)*_g(b-.56,.29)*(-a)
            y+=1.95*_g(x-41,12)*(-a)
            # Settle both heel and metatarsal heads on a common reference plane.
            q=(min(1,max(0,(k-15)/2)) * min(1,max(0,(21-k)/2))+
               min(1,max(0,(k-22)/2))*min(1,max(0,(27-k))))
            z=18+max(0,z-18)*(1-.82*q*_g(b,.44))
        if k>=8:
            z+=2.1*_g(x-43,10.5)*max(0,-b)**3
        if a>0 and k>=8:
            # A soft ridge from the instep, the surface falls toward the little toe.
            z-=2.15*max(0,b)*a*_g(x-59,16)
            z+=1.28*max(0,-b)*a*_g(x-50,13)
        if (k in [16,17,18] and abs(b)<.28 and a<0) or (k in [24,25,26] and abs(b)<.52 and a<0):
            z=18
        # The fifth metatarsal is shorter, followed by the transverse forefoot curve.
        u=min(1,max(0,(k-14)/12))
        x-=8.2*u*u*max(b,0)**1.55
        x-=1.1*u*u*max(-b,0)**2
        # Transition gradually to even spacing across metatarsal rays.
        if k>=19:
            h=((k-18)/9)**2
            target=_web()[i]
            y+=h*(target[1]-y)
            x+=h*(target[0]-81+8.2*max(b,0)**1.55+1.1*max(-b,0)**2)
        r.append((x,y,z))
    return np.array(r)

def foot(sign):
    """Return vertices and faces as lists, sign +1 left / −1 right."""
    if sign not in (-1,1):
        raise ValueError('E01 foot: use +1=L or -1=R')
    v=[]; f=[]
    def vert(xyz):
        v.append(xyz); return len(v)-1
    def course(new,old=None):
        ids=[vert(p) for p in new]
        if old is not None:
            for i in range(len(ids)):
                f.append([old[i-1],ids[i-1],ids[i],old[i]])
        return ids
    loop=None
    for k in range(len(FORM)):
        loop=course(_loft(k),loop)
    contour=course(_web(),loop)
    up=[contour[(19+i)%24] for i in range(11)]
    down=[contour[17-i] for i in range(11)]
    wall=[contour[18]]
    for i in [2,4,6,8]:
        p=(v[up[i]]+v[down[i]])*.5
        p[0]-=.09
        wall.append(vert(p))
    wall.append(contour[6])
    for j,(tx,ty,r,h) in enumerate(TOES):
        a=2*j
        loop=[up[a+1],up[a+2],wall[j+1],down[a+2],
              down[a+1],down[a],wall[j],up[a]]
        origin_x,origin_y=WEB[a+1,:2]
        for t,w,d,z0,u in PADS:
            cx=origin_x*(1-t)+tx*t
            cy=origin_y*(1-u)+ty*u
            if j==0: cy-=.18*sin(tau*t/2)
            # Each ray leaves the common web before rolling towards its tip.
            slope=(WEB[a+2,0]-WEB[a,0])/(WEB[a+2,1]-WEB[a,1])
            ring=[]
            for i in range(8):
                angle=tau*i/8
                along=sin(angle); elev=cos(angle)
                yy=r*w*along
                xx=yy*(slope*(1-t)**3-(ty-origin_y)/(tx-origin_x)*t)
                zz=h*d*.5*(elev+1)
                bottom=18.0+z0*(h/11.45)+(0.09 if j>=3 else 0)
                if elev>0:
                    # Soft break across the dorsal plane of the distal phalanx.
                    zz+=.19*(1-elev)*_g(t-.80,.105)
                    zz-=.16*elev*_g(t-.635,.044)
                    zz-=.27*max(0,t-.72)/.27*elev
                p=np.array([cx+xx,cy+yy,bottom+zz])
                if t<.1 and (i in [2,6]):
                    p[0]=v[loop[i]][0]+.67
                    p[1]=v[loop[i]][1]-.95*along
                if t<.1 and i in [1,3,5,7]:
                    p[0]=v[loop[i]][0]+1.28
                if t<.1 and i==3 and j in (2,3):
                    p[0]+=.18
                    p[1]-=.26
                    p[2]+=.63
                if j==4 and i in (5,6,7) and t>.1:
                    xx_correction=.81*_g(t-.19,.085)
                    p[0]+=xx_correction
                if t<.2:
                    p+=(np.asarray(v[loop[i]])-p)*(.29 if t<.1 else .075)
                ring.append(p)
            loop=course(ring,loop)
        tip=vert([tx+.28,ty,18+h*.415])
        for i in [0,2,4,6]:
            f.append([loop[i-1],tip,loop[(i+1)%8],loop[i]])
    p=np.array(v)
    # Local flow adjustment in the toe web and along the arch.
    neighbors=[set() for _ in v]
    for face in f:
        for i,a in enumerate(face):
            neighbors[a].update([face[i-1],face[(i+1)%4]])
    for _ in range(2):
        q=p.copy()
        for a in range(16*24,len(p)):
            row,idx=divmod(a,24)
            if a<648 and (idx in (0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,22,23)):continue
            w=.15 if a>=648 and (a<676 or (a-676)%89<16) else (.16 if a<648 else 0)
            if w==0: continue
            q[a]+=w*(p[list(neighbors[a])].mean(0)-p[a])
        p=q
    p[:,1]=sign*(p[:,1]+(66.7 if sign==1 else 67.4))
    if sign==-1:
        f=[a[::-1] for a in f]
    return (p*.001).tolist(),f
