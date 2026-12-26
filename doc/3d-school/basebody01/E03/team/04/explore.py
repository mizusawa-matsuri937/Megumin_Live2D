import numpy as np
from lab import *
from shoulder import _ease as e,_ramp,_split


def trial(p,side,p0=(.36,.0065,.008,30.,76.,20.,83.,62.,22.,20.,54.,795.,89.,.1)):
    x,u,z=p.T*1000
    u=u if side=='L' else -u
    a,b,c,start,end,uy,uy1,w0,w1,clo,clw,zlo,zw,lost=p0
    d=877.-z
    g=e((d-start)/(end-start))
    q=_ramp(a+b*d+c*(u-82))
    mid=uy+(uy1-uy)*g
    wide=w0+(w1-w0)*g
    gap=_ramp(.5+(u-mid)/wide,.21)
    arm=q*gap
    band=e((u-clo)/clw)*e((z-zlo)/zw)
    return _split(p,side,arm,band)


def report(fn):
    skin,shirt=surface('L')
    for plane,angle in [('side',90),('side',155),('front',90),('front',155),('side',8)]:
        tr=pose('L',plane,angle)
        for surf in skin,shirt:
            v,f=surf['v'],surf['f']
            w=np.stack(list(fn(v,'L').values()),1)
            a,b=f[:,[0,1,2]].ravel(),f[:,[1,2,0]].ravel()
            d=deform(v,w,tr)
            k=length(d[a]-d[b])/length(v[a]-v[b])
            r,t=dq(*tr,w[f].mean(1))
            n=r.apply(normal(v,f))
            m=normal(d,f)
            dots=(m*n).sum(1)/np.maximum(length(m)*length(n),1.e-24)
            print(plane,angle, 'min/99/max, minDot', np.round([k.min(),np.quantile(k,.99),k.max(),dots.min()],3),'worst XYZ',np.round(v[a[k.argmax()]]*1e3,1), 'opposed',int((dots<=0).sum()))
if __name__=='__main__':
    report(lambda p,s:trial(p,s,(.37,.0064,.0086,32.,88.,66.,82.,50.,14.,20.,54.,795.,89.,.1)))
