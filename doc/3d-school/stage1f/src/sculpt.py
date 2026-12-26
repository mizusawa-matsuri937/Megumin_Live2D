"""1F. Sections in model space. All numbers in mm. Face looks along -Y.

Depth is split into separate facial, cranial and submandibular curves.
The sagittal nose and muzzle are narrow fields on the transverse face.
There is no pose, projection or camera argument.
"""
from bisect import bisect_right
from math import exp, sqrt
from functools import lru_cache

# z, half-width, Y cheek base, Y lateral tangent, Y rear envelope, power
# The short underside below 1247 reaches the throat before the jaw turns.
# Upper 3/4 of the cranium follow the common scale of sheet 02.
PROFILE=(
 (1237, 0,-89,-89,-89,2),
 (1237.15,2.1,-91,-88,-84,2),
 (1237.6,4.9,-92.7,-86,-77,2),
 (1239,9.4,-95.3,-81,-62,2),
 (1241.4,14.8,-97.4,-74,-46,2.02),
 (1244,20.5,-98.6,-67,-34,2.06),
 (1248,29,-99.5,-56,-19,2.10),
 (1253,38.3,-100.4,-44,-6,2.15),
 (1258,46.0,-101.8,-33,6,2.19),
 (1264,53.5,-103.9,-22,23,2.24),
 (1270,59.6,-106.2,-15,35,2.28),
 (1277,64.8,-108.4,-10.8,41.3,2.31),
 (1283,68.5,-109.8,-10.3,44.6,2.35),
 (1290,71.4,-110.1,-10,50.4,2.39),
 (1300,74.9,-109.6,-10.4,60.6,2.42),
 (1310,78.5,-108.2,-11.8,70.1,2.42),
 (1321,82,-106.3,-12.6,79.2,2.37),
 (1333,85.7,-105.3,-12.3,86,2.32),
 (1344,88.5,-107.0,-11.3,90.8,2.30),
 (1355,90.6,-112.0,-10.8,94,2.26),
 (1366,92.8,-116.3,-10.4,96,2.21),
 (1383,94.45,-117.6,-10.1,97,2.12),
 (1396,94.0,-116.6,-10.2,95.7,2.08),
 (1407,92.8,-114.6,-10.4,93.8,2.05),
 (1420,90,-111,-10.5,89.9,2.04),
 (1433,85.4,-105,-10.1,84.1,2.04),
 (1446,78.5,-96.0,-9.8,76.3,2.04),
 (1459.5,67.6,-83.8,-9.6,64.4,2.04),
 (1468,57.5,-71.3,-9.0,52.9,2.02),
 (1475,45.3,-57.9,-8.2,41.7,2),
 (1480,33.6,-44.1,-7.6,29.5,2),
 (1483,22.9,-31.5,-6.1,18.2,2),
 (1484.6,13.1,-19.2,-4.1,11.,2),
 (1485.35,6.0,-8.1,-1.1,5.45,2),
 (1485.55,0,0,0,0,2)
)

# Independent relief above the cheek base. Small philtrum, rounded upper
# and lower vermilion, sublabial hollow and a chin pad in near-continuity.
RELIEF=(
 (1237,0,14),(1240,0,14),(1246,.68,16),(1252,1.31,17),
 (1257,.85,16),(1260,1.05,15),(1263,2.61,14.7),(1266,3.91,14),
 (1268.7,4.1,14.1),(1270.8,3.95,14.1),(1272.1,4.67,14.5),
 (1273.75,5.62,14.5),(1276.25,5.84,14.3),(1279.2,5.71,14.1),
 (1283.5,5.85,13.8),(1286.7,6.6,12.8),(1290.2,9.1,11.8),
 (1295,12.4,11.6),(1300,15.6,11),(1303.5,16.95,10.9),
 (1305.2,16.87,10.9),(1307.7,15.05,11.2),(1312.5,10.2,12.2),
 (1318,6.04,13.6),(1325,3.81,14.2),(1333,3.20,14.3),
 (1341,3.42,15.0),(1349,3.14,17),(1358,1.13,19),(1369,0,22)
)

@lru_cache(maxsize=8192)
def _cubic(table,z):
    i=max(0,min(len(table)-2,bisect_right(table,(z,1e6))-1))
    a,b,c,d=[table[max(0,min(len(table)-1,k))] for k in (i-1,i,i+1,i+2)]
    h=c[0]-b[0]
    t=max(0,min(1,(z-b[0])/h))
    def slope(x,y):return 2*x*y/(x+y) if x*y>0 else 0
    out=[]
    for j in range(1,len(b)):
        v=(c[j]-b[j])/h
        left=v if a==b else slope((b[j]-a[j])/(b[0]-a[0]),v)
        right=v if d==c else slope(v,(d[j]-c[j])/(d[0]-c[0]))
        out.append(b[j]+(c[j]-b[j])*t+h*t*(1-t)*((1-t)*(left-v)+t*(v-right)))
    return tuple(out)

def section(z):return _cubic(PROFILE,z)
def smooth(t):
    t=max(0,min(1,t))
    return t*t*(3-2*t)

def lens(x,z):
    """Convex optical surface. A shallow central zone bends into the outer sclera."""
    dx=abs(x)-43.5
    dz=z-1333.
    cornea=-94.22+.216*dx+.01065*dx*dx+.0074*dz*dz-.031*dz
    limbus=.000492*max(0,dx)**3
    return cornea+limbus*(1-.22*smooth((dz-2)/11))

def skin(x,z):
    w,f,mid,back,p=section(z)
    x=abs(x)
    u=min(1,x/max(.0001,w))
    y=mid-(mid-f)*max(0,1-u**p)**(1/p)
    if z<1240 or z>1418 or u==1:return y
    h,r=_cubic(RELIEF,z)
    nose=h*exp(-(x/r)**2)
    # Keep a round cheek under the orbital shelf and a supple corner of the mouth.
    pad=(5.85*exp(-((z-1297)/20.)**2-((x-45)/25.5)**2)+
         1.43*exp(-((z-1278)/17)**2-((x-37)/23)**2))*(1-exp(-(x/17)**2))
    bow=2.38*exp(-((x-20)/10.)**2-((z-1272)/12)**2)*(1-exp(-(x/9)**2))
    jaw=4.02*exp(-((z-1269)/21.7)**2-((x-29)/23.5)**2)*(1-exp(-(x/14.5)**2))
    y-=(nose+pad-bow-jaw)*(1-u**12)**2
    # Broad socket, proud supraorbital rim. The eye annulus finishes the
    # change of slope and meets the separate corneal surface with a lip.
    y+=4.9*exp(-((x-35)/23.)**2-((z-1334)/23)**2)*(1-exp(-(x/13)**2))*(1-u**12)
    y-=1.0*exp(-((x-51)/22.)**2-((z-1361)/14.)**2)*(1-u**12)
    # Lateral rim and temporal turn. Carry the bridge over the medial corner,
    # tuck the upper orbit under the brow, and roll into the cheekbone.
    y-=1.52*exp(-((x-68)/11.8)**2-((z-1339)/22.5)**2)*(1-u**16)
    y-=1.94*exp(-((x-13)/7.9)**2-((z-1332)/16.8)**2)*(1-exp(-(x/6.5)**2))*(1-u**12)
    y+=2.8*exp(-((x-37)/16.8)**2-((z-1358)/12.8)**2)*(1-u**12)
    return y
