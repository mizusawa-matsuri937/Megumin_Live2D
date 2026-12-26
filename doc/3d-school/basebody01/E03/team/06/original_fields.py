"""Local control for the rejected narrow first-web candidate."""
from hands import DIGITS, MCP, PIP, DIP, WIDTH, _smooth, np
def original_fields(q):
    """Smooth partition on the palm at the base, isolated distal branches."""
    x,y,z=q.T
    web=_smooth(z,.315,.416)
    thumb=_smooth(z,.535,.440)*_smooth(y-.15*(x+.025),.087-.079*web,.103+.013*web)
    thumb*=1.-_smooth(x,-.005,.062)*(1.-_smooth(y,.079,.122))
    palm=_smooth(z,.54,.416)
    # y runs pinky to index. At the interfinger webs, leave a broad and continuous
    # partition which contracts into the actual air gap toward the terminals.
    blend=_smooth(z,.184,.314)
    h=.003+.014*blend
    cuts=[-.111+.015*_smooth(z,.25,.355),-.0475,.020]
    gates=[_smooth(y,c-h,c+h) for c in cuts]
    slots=[1.-gates[0],gates[0]-gates[1],gates[1]-gates[2],gates[2]]
    w={}
    cm=_smooth(z,.55,.42)
    mp=_smooth(z,.445,.337)
    ip=_smooth(z,.351,.292)
    w['thumb.01']=thumb*(cm-mp)
    w['thumb.02']=thumb*(mp-ip)
    w['thumb.03']=thumb*ip
    assigned=thumb*cm
    fingers=(1.-thumb)*_smooth(y,.100,.086)
    for i,d in enumerate(DIGITS[:4]):
        slot=slots[i]*fingers
        a,b,c=(_smooth(z,r[i]+width*.5,r[i]-width*.5)
               for r,width in zip((MCP,PIP,DIP),WIDTH[:,i]))
        w[d+'.01']=slot*(a-b)
        w[d+'.02']=slot*(b-c)
        w[d+'.03']=slot*c
        assigned+=slot*a
    free=np.maximum(1.-assigned,0.)
    w['hand']=free*(1.-palm)
    w['palm']=free*palm
    return w

