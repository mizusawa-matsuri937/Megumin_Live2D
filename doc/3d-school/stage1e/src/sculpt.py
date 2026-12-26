"""1E sculpting guides, mm. Each row designs the entire horizontal volume.
    height | half breadth | central depth | back Y | cheek exponent
The inner table uses positive forward distances for reading profiles.
All displacements are object-space. There is no camera input in this module.
"""
from math import exp, sqrt


# Four independent silhouette curves for width, chin tangent, floor of
# the mandible and lateral wrap, interpolated along the lower face.
# Z;  A: fine inset; B: rolled underside; C: receding screen profile.
SECTIONS = [
 (1237,     (0,91,91),          (0,82,82),         (0,75,75)),
 (1237.25,  (3,93.3,87.4),      (3.2,85.2,77.4),   (3.27,78.4,69.9)),
 (1238,     (6.4,95.6,83.6),    (6.6,88.1,72.1),   (6.88,81.7,64.4)),
 (1241,     (12.6,98.6,73.8),   (13.1,92,60.8),    (13.3,86.1,54.5)),
 (1246,     (21.8,100.4,58),    (22.3,94.6,46.9),  (21.6,89.9,42.1)),
 (1252,     (31.6,101.6,40),    (32.4,96.6,32.6),  (31.4,92.6,29.3)),
 (1258,     (39.55,103.1,22),   (41.2,98.8,18.1),  (40.1,96.4,15)),
 (1264,     (46.55,105.3,6),    (48.1,102.6,4.4),  (47.5,100.5,2)),
 (1270,     (52.05,107.3,-8),   (53.6,106.2,-9),   (52.4,104.6,-9)),
 (1278,     (59.45,109.4,-23),  (60.5,109.8,-24),  (59.8,108.8,-23.5)),
 (1286,     (65.8,110.3,-34),   (66.4,111.5,-35),  (66,111.3,-35)),
 (1296,     (72.3,109.8,-46),   (72.25,110.3,-46), (72.3,110.6,-46)),
 (1304,     (76,109.35,-54),    (76,109.0,-54),    (76,109.35,-54)),
 (1316,     (80.3,109,-63),     (80.3,108.5,-63),  (80.3,108.2,-63)),
 (1330,     (84,110,-71),       (84,109,-71),      (84,108.8,-71)),
 (1347,     (86.7,111,-78.5),   (86.7,111,-78.5),  (86.7,110.9,-78.5)),
 (1363,     (88.7,111.4,-83),   (88.7,111.4,-83),  (88.7,111.4,-83)),
]
# Optional independent cheek and temple shaping, never camera-dependent.
GUIDES={
 'A':(1, 1.1,1.7,  1.7, 9.4,  2.15, 1.6, .50),
 'B':(2, 3.8,4.5,  4.9, 8.0,  3.9,  2.9, .86),
 'C':(3, 4.7,6.4,  6.0, 9.1,  5.1,  3.9,1.0),
}
# A/B/C are independently reviewable. Later IDs retain the study values
# used in the subsequent controlled comparisons. Z is the assembled edit.
PASSES='FGHIJKLMNPQRSTUVWXYZ'
def guide(code,original):
    if code in 'DE'+PASSES:return refine(code,original)
    raw=GUIDES[code]
    i=raw[0]
    profile=[]
    for row in SECTIONS:
        z=row[0]
        x,f,b=row[i]
        q=2.+.35*exp(-((z-1327)/40)**2)+.14*exp(-((z-1293)/22)**2)
        profile.append((z,x,-f,-b,q))
    profile.extend(row for row in original if row[0]>1363)
    return profile,raw

def marks(opt,section,x,z):
    i,lead,cheek,eye,tip,lip,corner,t=opt
    w,F,B,q=section
    u=min(1.,abs(x)/max(w,.00001))
    # Independent lateral station at a given height. This puts the lower
    # lateral jaw into the curve long before the cheek reaches eye height.
    mid=(F+B)*.5-lead*exp(-((z-1270)/33)**2)*min(1.,(z-1237)/8)
    if i>=6:
        mid-=3.65*exp(-((z-1262.)/16.5)**2)*min(1.,(z-1237)/8.)
    if i>=13:
        mid-=2.5*exp(-((z-1260)/14.)**2)*min(1.,(z-1237)/10.)
    return mid,u

def relief(opt,x,z,u):
    i,lead,cheek,eye,tip,lip,corner,t=opt
    x=abs(x)
    # Envelope vanishes at the lateral meridian and chin pole.
    fade=min(1.,max(0.,(z-1237)/4))*(1-u**16)**2
    # Malar pad and the transition from infraorbital plane to upper lip.
    pad=cheek*exp(-((z-1283)/26)**2)*exp(-((x-42)/24)**2)*(1-exp(-(x/17)**2))
    # The apex and radix are independently controlled. A long shallow
    # superior ramp meets a much shorter plane toward the columella.
    ridge=4.1*exp(-((z-1310)/18)**2-(x/13)**2)
    apex=tip*exp(-((z-1302.9)/(11.7 if z>1302.9 else 8.0))**2-(x/8.4)**2)
    base=1.65*exp(-((z-1294)/7.4)**2-(x/11.0)**2)
    # Upper muzzle, two vermilion volumes, lower dimple and mental pad.
    muzzle=lip*exp(-((z-1270)/9.7)**2-(x/13.45)**2)
    upper=(.72+.67*t)*exp(-((z-1272.4)/2.85)**2-(x/13.6)**2)
    lower=(1.03+1.13*t)*exp(-((z-1265.9)/3.1)**2-(x/10.9)**2)
    groove=(.75+.96*t)*exp(-((z-1261.4)/3.3)**2-(x/13.4)**2)
    chin=(.82+.61*t)*exp(-((z-1254)/6.7)**2-(x/16.2)**2)
    bow=corner*exp(-((x-21.8)/10.9)**2-((z-1271.2)/10.8)**2)*(1-exp(-(x/10)**2))
    # Keep the glabella quiet. The socket, lid rim and lens use this same
    # baseline so a change of curvature cannot decouple the eyelash roots.
    outer=eye*exp(-((x-64.)/23)**2-((z-1338)/31)**2)
    inner=1.35*t*exp(-((x-29.)/11)**2-((z-1333)/24)**2)
    if i>=4:
        outer+=brow(z,x,t)
        chin=1.67*exp(-((z-1251)/7.1)**2-(x/16)**2)
        groove=1.0*exp(-((z-1260)/4.45)**2-(x/14)**2)
        lower=1.68*exp(-((z-1266.45)/2.92)**2-(x/12.8)**2)
        upper=.91*exp(-((z-1273)/3.6)**2-(x/14)**2)
    if i>=6:
        chin=2.45*exp(-((z-1253.3)/6.15)**2-(x/16.8)**2)
        groove=1.52*exp(-((z-1259)/4.25)**2-(x/14.5)**2)
        # Continue the labial trough around the cheek, not forwards.
        bow+=1.10*exp(-((x-19.5)/9.1)**2-((z-1273)/8.4)**2)*(1-exp(-(x/9)**2))
        muzzle+=.44*exp(-((z-1271)/8.)**2-(x/13.5)**2)
        p=(.6 if i==6 else 1.)
        outer+=p*2.4*exp(-((x-16)/13)**2-((z-1331)/15.9)**2)
        outer+=.82*exp(-((x-50)/16)**2-((z-1348)/16.5)**2)
    if i>=8:
        # The small turn on the underside begins below the commissure.
        bow+=(2.15 if i==8 else 3.05 if i==9 else 2.25)*exp(-((x-21.5)/9.7)**2-((z-1272.4)/8.3)**2)*(1-exp(-(x/9.)**2))
        # Return the medial wall to the bridge gradually without lifting
        # the high part of the brow. Leave the centre of the iris free.
        outer+=(1.75 if i==8 else 2.35)*exp(-((x-22.)/10.75)**2-((z-1331.)/16.3)**2)
        outer-=1.65*exp(-((x-66)/15.)**2-((z-1347)/11.3)**2)
        outer-=1.04*exp(-((x-54.)/17.)**2-((z-1337)/18.)**2)
    if i>=10:
        # Preserve eye thickness at a tangent and soften the lateral dimple.
        pad-=.78*exp(-((x-34)/14)**2-((z-1273)/11)**2)
        apex+=.37*exp(-((z-1303.0)/6.25)**2-(x/7.4)**2)
        outer+=.90*exp(-((x-23.)/8.6)**2-((z-1332.)/13.)**2)
    if i>=13:
        # Softly distribute the crease across the orbicularis.
        bow*=.36
        pad-=.76*exp(-((x-31)/14)**2-((z-1275)/13)**2)
    if i>=15:
        # Give the upper outer lid a low, soft arc when seen from above.
        # Retain an uninterrupted bridge on the inner side.
        outer+=1.92*exp(-((x-65)/16.8)**2-((z-1351.)/14.)**2)
        pad-=1.44*exp(-((x-42.)/17.)**2-((z-1293)/15.8)**2)
    if i>=19:
        # Longer plane under the lip, shallow concavity and a small curved apex.
        groove=.92*exp(-((z-1260)/5.45)**2-(x/14.5)**2)
        chin=1.89*exp(-((z-1252.65)/7.4)**2-(x/16.8)**2)
        lower=.8*exp(-((z-1266.7)/4)**2-(x/12.2)**2)
        muzzle-=.43*exp(-((z-1267)/5.45)**2-(x/12.)**2)
    if i>=21:
        # Ease the temporal return just below the tail of the upper lid.
        outer-=(2.65 if i==21 else 3.75)*exp(-((x-62.)/11.8)**2-((z-1340.)/10.5)**2)
    if i>=23:
        # Taper the far canthus into the ridge, reducing exposed wall at grazing angles.
        outer+=2.7*exp(-((x-25)/12.5)**2-((z-1340.)/9.2)**2)
        outer-=(2.85 if i==23 else 1.60)*exp(-((x-63.)/12.)**2-((z-1340.)/8.2)**2)
    return fade*(pad+ridge+apex+base+muzzle+upper+lower-groove+chin-bow+outer-inner)

# A second pass after silhouette and pitch review. Two separate forehead,
# orbital and mental curves. Keep a visible roll below the lip at pitch.
SECOND=[
 (1237,   0,   86.0,86.0,2),
 (1237.075,1.49,87.55,84.1,2),
 (1237.25,2.76,88.85,82.45,2),
 (1238,   5.53,91.35,78.6,2),
 (1241,  11.5,95.0,68.3,2.01),
 (1246,  20.5,97.2,51.6,2.04),
 (1252,  30.7,98.65,35.0,2.08),
 (1258,  39.3,101.1,18.7,2.15),
 (1264,  46.6,104.6,4.2,2.23),
 (1270,  53,107.0,-8,2.32),
 (1278,  60.25,109.4,-23,2.42),
 (1286,  66.15,110.55,-34,2.48),
 (1296,  72.25,109.88,-46,2.44),
 (1304,  76,109.3,-54,2.4),
 (1316,  80.3,109,-63,2.36),
 (1330,  84,110,-71,2.36),
 (1347,  86.7,111.2,-78.5,2.42),
 (1363,  88.7,111.5,-83,2.49),
]
def refine(code,orig):
    variant,st=(4,.76) if code=='D' else (5,1.)
    raw=variant,3.85,1.74,1.85,9.2,1.72,2.24,st
    if code in PASSES:
        raw=6+PASSES.index(code),4.,1.50,1.8,9.,1.70,2.15,.75
    profile=[]
    for z,w,a,b,q in SECOND:
        gain=1.6*exp(-((z-1237)/12)**2) if code=='E' else 0
        if code in PASSES:
            gain=1.25*exp(-((z-1237)/12)**2)
            w+=.34*exp(-((z-1261)/6.9)**2)*min(1.,(z-1237)/10)
        profile.append((z,w,-a+gain,-b+gain,q))
    return profile+[v for v in orig if v[0]>1363],raw

def brow(z,x,st):
    # Emphasise the outer lid's arc rather than rotating the entire eye plane.
    x=abs(x)
    canopy=exp(-((z-1349)/16.8)**2)
    temporal=exp(-((x-69)/16.8)**2)
    inner=exp(-((x-29)/14.)**2-((z-1344)/16)**2)
    bridge=exp(-(x/12.)**2-((z-1329)/15.8)**2)
    return st*(6.5*canopy*temporal-2.04*inner+1.85*bridge)

def settle(objs,opt):
    # Continuous reshaping applied to all anterior facial components, no view driver.
    t=opt[-1]
    for ob in objs:
        if ob.type!='MESH':continue
        for v in ob.data.vertices:
            x,y,z=v.co*1000.
            if y>=-44 or z<1302 or z>1407:continue
            a=min(1.,(-44-y)/26.)
            a=a*a*(3-2*a)
            x=abs(x)
            outer=exp(-((x-72)/15.8)**2-((z-1346)/14.2)**2)
            inner=exp(-((x-29)/11.9)**2-((z-1340)/12.2)**2)
            brow_in=exp(-((x-24)/16.8)**2-((z-1381)/10)**2)
            brow_out=exp(-((x-57)/15.4)**2-((z-1384)/12)**2)
            if opt[0]>=6:
                # Restore the round outer third of the crease in profile
                # while keeping the triangular point low in the frontal view.
                outer*=.77 if x<72 else .77+.23*min(1.,(x-72)/3.)
            if opt[0]>=15:outer+=.26*exp(-((x-73)/6.)**2-((z-1346.)/8.)**2)
            if opt[0]>=17:
                gain=.66 if opt[0] in (17,19,20,21,22,23,24,25) else 1.
                # A shallow arch rolls all the way into the temporal point.
                arc=exp(-((x-46)/14.)**2-((z-1345)/10.)**2)
                flick=exp(-((x-74)/9.)**2-((z-1345)/11.)**2)
                if not ob.name.startswith(('Face.Iris','Face.Catch','Face.Spark','Face.Tick','Face.Bounce')):
                    v.co.y-=.001*a*gain*(4.7*flick-1.0*inner)
                v.co.z+=.001*a*gain*(1.14*arc+.65*inner-1.10*flick)
            if opt[0]==25:
                arc=exp(-((x-50.)/13.5)**2-((z-1346.)/10.5)**2)
                tail=exp(-((x-69.)/10.5)**2-((z-1347.)/10.)**2)
                v.co.z+=.001*a*(1.20*arc-.82*tail+.31*inner)
            v.co.z+=.001*t*a*(1.04*inner-3.25*outer+1.9*brow_in-1.2*brow_out)
        ob.data.update()

def commissure(section,opt,x,z,previous):
    # Monotonic transverse support: a smooth semicircular contour multiplied
    # by a rational shape function. Keep depth at the axis, width and the
    # side tangency at every level. No geometry is keyed to the camera.
    w,F,B,q=section
    cy,u=marks(opt,section,x,z)
    u2=u*u
    t=exp(-((z-1270)/19.0)**4)
    b=(.84 if opt[0]==11 else .64)*exp(-((z-1271)/16.5)**2)
    if opt[0]>=13:
        t=exp(-((z-1270)/(14.8 if z>1270 else 17.8))**2)
        b=(.88 if opt[0]==13 else .74)*exp(-((z-1270)/24.)**2)
    if opt[0]>=15:
        b=(1.10 if opt[0]!=16 else .975)*exp(-((z-1270)/23.)**2)
        t=exp(-((z-1270)/(14.0 if z>1270 else 16.6))**2)
    if opt[0]>=19:
        b=(.98 if opt[0]!=20 else .86)*exp(-((z-1270)/21.)**2)
    if opt[0]==25:b=1.145*exp(-((z-1270)/20.)**2)
    front=F-relief(opt,0,z,0)
    y=cy-(cy-front)*sqrt(max(0.,1.-u2))*(1.-b*u2/(1.+(3.35 if opt[0]<13 else 4.40 if opt[0]<15 else 5.20 if opt[0]<19 else 6.20)*u2))
    return previous+(y-previous)*t
