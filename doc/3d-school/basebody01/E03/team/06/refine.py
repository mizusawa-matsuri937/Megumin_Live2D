"""Alternate first-web parameterization. Does not change published weights."""
from hands import *
import hands
from hands import _smooth
original=hands._fields

class Web:
    def __init__(self,par):
        self.par=par
    def __call__(self,q):
        x,y,z=q.T
        k1,k2,k3,k4,k5,k6,k7,k8=self.par
        ramp=_smooth(z,.247,.328)
        web=_smooth(z,k1,k2)
        fade=_smooth(z,.535,.440)
        u=y-(.15+(k3-.15)*ramp)*(x+.01)
        lo=.087+(.0+k4-.087)*ramp-k5*web
        hi=.103+(k6-.103)*ramp+k7*web
        thumb=fade*_smooth(u,lo,hi)
        thumb*=1.-_smooth(x,k8,.062)*(1.-_smooth(y,.079,.122))
        palm=_smooth(z,.54,.416)
        blend=_smooth(z,.185,.284)
        h=.0035+.0155*blend
        cuts=[-.113+.017*_smooth(z,.25,.355),-.049+.004*_smooth(z,.20,.28),.019-.0015*_smooth(z,.20,.28)]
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
        fingers=(1.-thumb)*_smooth(y,.125,.085)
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

trial_params={
    'D1':(.315,.416,.32,.077,.05,.114,.015,-.005),
    'D2':(.325,.430,.32,.078,.049,.112,.018,-.005),
    'D3':(.335,.430,.32,.078,.045,.112,.009,-.005),
    'D4':(.320,.430,.42,.080,.045,.115,.007,-.005),
    'D5':(.320,.430,.25,.076,.046,.109,.012,-.005),
    'D6':(.310,.430,.38,.074,.050,.107,.018,-.005),
    'D7':(.310,.430,.45,.076,.054,.109,.010,-.015),
    'D8':(.310,.430,.42,.072,.042,.109,.015,-.012),
}
def subset(part):
    with np.load(HERE.parents[1]/'work'/(part+'L.npz')) as m:
        p=m['v'][::25].astype(float)
        x,y,z=local(p,'L').T
    return p[(y>.045)&(z>.21)&(z<.46)]

if __name__=='__main__':
    from trial import assess
    hp=subset('hand');gp=subset('glove')
    for tag,field in [('B',original)]+[(n,Web(p)) for n,p in trial_params.items()]:
        hands._fields=field
        print(tag,end=' ')
        for pts in (hp,gp):
            o=assess(pts,'L','fist')
            print(np.array([o['det']['min'],o['min_stretch']['min'],o['max_stretch']['p99'],o['max_stretch']['max']]).round(3),end=' ')
        print()
