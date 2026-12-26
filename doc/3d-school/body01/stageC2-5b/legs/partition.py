"""Host face assignment. Region names map directly to the parent clothing palette."""
import cut as C
import numpy as np
from surface import comp
from proof import render
from cut import KEYS,SKIN,STOCK,WRAP,WRAP_EDGE,BOOT,CUFF,LACE,SOLE,INNER,cut,choose
def segment(leg):
    x,y,z,r,g,b,n,t,p,i,j,ell=C.x,C.y,C.z,C.r,C.g,C.b,C.n,C.t,C.p,C.i,C.j,C.ell
    zone=np.full(len(t),-1,'i')
    rx=x-.0231
    ry=y-np.sign(y)*(.06455-np.sign(y)*.00045-.043*(z-.245))
    rho=np.maximum(1e-6,np.hypot(rx,ry))
    rad=(n[:,0]*rx+n[:,1]*ry)/rho
    angle=rx/rho
    mid=leg&(z>.455)&(z<.494)
    st=cut(mid,np.where(y<0,(g-b-8)/12,(r-157)/75).clip(-1,1),w=1.7,geo=.13,contrast=18)
    skin=choose(leg&((z>=.494)|st))
    # The sock or wrap lies inside the folded rim. Use both albedo and
    # outward surfaces in the V notch where old texture colors mix.
    throat=leg&(z>.253)&(z<.302)
    evidence=np.where(y<0,(b-121)/54,(b-g-1)/11)
    evidence=np.where(z<.289,np.minimum(evidence,(rad-.26)*3),evidence)
    evidence=np.where(z<.289,np.minimum(evidence,(.0334-rho)*1700),evidence)
    leg_high=cut(throat,evidence.clip(-1.5,1.5),w=2.1,geo=.27,contrast=28)
    socks=choose(leg&~skin&((z>=.302)|leg_high))
    zone[skin]=SKIN
    socks |= leg&~skin&(z>.289)
    zone[socks&(y<0)]=WRAP;zone[socks&(y>0)]=STOCK
    boot=leg&~(skin|socks)
    zone[boot]=BOOT
    bottom=boot&(z<.038)
    # Dark heel and forefoot rubber are continuous through the arch.
    so=cut(bottom,((79-r)/20).clip(-1,1),w=2.15,geo=.175,contrast=13)
    zone[choose(so)]=SOLE
    # The C01 bow is joined at the knot and portions of the ribbon tails.
    near=boot&(x>.055)&(abs(ry)<.023)&(z>.202)&(z<.266)
    limit=np.interp(z,[.217,.227,.230,.236,.239,.246,.252,.257,.260],[.0648,.0654,.06545,.06523,.06505,.0646,.0639,.0634,.0644])
    evidence=np.minimum((81-r)/15,(x-limit)*2000)
    # Moving threshold across the tail roots avoids including the bevel of the cuff.
    edge_y=np.abs(y-np.sign(y)*(.06455-np.sign(y)*.00045)-.00016)
    limit_y=.00983-.181*(z-.230)+.00032*(y>0)
    evidence=np.where(z<.2366,np.minimum(evidence,(limit_y-edge_y)*2400),evidence)
    evidence=np.minimum(evidence,(.260-z)*1200)
    evidence=np.maximum(evidence,(x-.0674)*1300)
    lace=choose(cut(near,evidence.clip(-1.6,1.6),w=2.1,geo=.19,contrast=14))
    zone[lace]=LACE
    # At the lower edge the leather turns inside and returns into the shaft.
    # Along the front center, the shaft extends under the ribbon, between two folds.
    rest=boot&~lace
    lower=rest&(z>.217)&(z<.264)
    lip=.0360+.0046*np.maximum(angle,0)**7
    shaft=(lip-rho)*1350
    shaft=np.minimum(shaft,(rad-.49)*5)
    shaft=np.minimum(shaft,(n[:,2]+.61)*4)
    shaft=np.minimum(shaft,(.251-z)*830)
    shaft=np.maximum(shaft,np.minimum((.0060-abs(ry))*750,(angle-.93)*70))
    shaft=np.minimum(shaft,(.2579-z)*1400)
    shaft=choose((cut(lower,shaft.clip(-1.3,1.3),w=2.35,geo=.17,contrast=29)|(z<=.217))&rest)
    cuff=rest&~shaft
    zone[cuff]=CUFF
    # Inner folds comprise the underside and the return surface at the boot top.
    bottom_band=cuff&(z>.225)&(z<.249)
    under=cut(bottom_band,np.maximum((.27-rad)*2.2,(-.68-n[:,2])*3.6).clip(-1.3,1.3),w=2.35,geo=.3,contrast=34)
    mouth=cuff&(z>.256)&(z<.302)
    inside=cut(mouth,np.minimum((.0344-rho)*570,(.0-rad)*3).clip(-1.2,1.2),w=2.9,geo=.35,contrast=25)
    zone[choose(inside)|choose(under)]=INNER
    # Remove ambiguous minute areas by shared-edge connectivity.
    zone[(zone==STOCK)&~choose(zone==STOCK,1)]=SKIN
    for _ in range(2):
        small=(zone==CUFF)&~choose(zone==CUFF)
        cl=comp(len(p),i,j,small)
        cross=small[i]^small[j]
        source=np.where(small[i[cross]],i[cross],j[cross])
        dest=np.where(small[i[cross]],j[cross],i[cross])
        length=ell[cross]
        for code in np.unique(cl[source]):
            idx=cl[source]==code
            new=np.bincount(zone[dest[idx]],weights=length[idx]).argmax()
            zone[small&(cl==code)]=new

    return zone

def samples(zone,leg):
    v,t,x,y,z=C.v,C.t,C.x,C.y,C.z
    colors=np.array([[246,184,148],[95,75,137],[184,217,244],[162,202,214],[181,98,63],[249,177,58],[157,28,107],[46,52,79],[40,167,148]],dtype=np.uint8)
    cc=colors[zone]
    render('zones',v,t[leg],cc[leg],views=(0,180,51,-59),height=1300,center=(.03,0,.314),scale=1950,width=455,diff=.57)
    for s,tag in [(-1,'r'),(1,'l')]:
        m=leg&(y*s>0)&(z>.202)&(z<.292)
        render('lip'+tag,v,t[m],cc[m],views=((0,0),(28,28),(-43,-24)),width=526,height=637,scale=5600,center=(.03,s*.064,.244),diff=.81)
    m=zone==LACE
    render('knots',v,t[m],np.zeros_like(cc[m])+215,views=((0,0),(30,-25)),width=810,height=395,scale=4390,center=(.064,0,.239),diff=1)
    m=leg&(z>.198)&(z<.30)
    render('rear',v,t[m],cc[m],views=((180,20),(180,-19)),width=800,height=600,scale=3400,center=(.02,0,.25),diff=.64)
    m=leg&(z<.042)&(y>0)
    render('sole_check',v,t[m],cc[m],views=((0,0),(90,0)),width=790,height=280,scale=5890,center=(.05,.064,.021),diff=.8)
    m=leg&(z<.06)
    render('sole',v,t[m],cc[m],views=((0,-5),(90,-10),(180,0),(-90,0)),width=450,height=191,scale=2100,center=(.05,0,.029),diff=.61)
