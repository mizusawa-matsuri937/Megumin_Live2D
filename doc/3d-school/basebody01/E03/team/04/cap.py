"""Softer sleeve crown from a shared rest-space shoulder-weight residual."""
from lab import *
from shoulder import _ease as e,_split
def cap(p,side,a=.14):
    x,y,z=p.T*1000
    y=y if side=='L' else -y
    base=shoulder.weights(p,side)
    w=base['upper_arm.'+side]
    b=e((y-21.)/54.)*e((z-799.)/82.)
    # projected shoulder peak
    field=e((y-86.)/26.)*e((z-806.)/52.)*e((914.-z)/34.)*np.exp(-((x-32.)/25.)**2)
    return _split(p,side,w+(1.-w)*a*field,b)

def inspect(fn):
    for plane,angle in [('side',90),('side',145),('side',160),('front',90),('front',155),('side',8)]:
        tr=pose('L',plane,angle)
        dots=[];ratios=[];notch=[]
        for d in surface('L'):
            p,f=d['v'],d['f']
            w=np.stack(list(fn(p,'L').values()),1)
            q=deform(p,w,tr)
            r,_=dq(*tr,w[f].mean(1))
            n=r.apply(normal(p,f));m=normal(q,f)
            ratio=length(m)/length(n)
            dots.append(np.min((m*n).sum(1)/(length(m)*length(n))))
            ratios.append([ratio.min(),ratio.max()])
            x,y,z=q.T*1000
            if plane=='side' and angle==90:
                h=z+.14*(x-45.)
                hs=np.array([h[np.abs(y-u)<3.].max() for u in np.arange(81.,160,4.)])
                notch.append([hs.min(),hs[-1]-hs.min(),hs.max()])
        print(plane,angle,'dots',np.round(dots,3),'area',np.round(ratios,3).ravel(),np.round(notch,3).ravel(),flush=True)
if __name__=='__main__':
    for a in (.0,.4,.6,.8):
        print(a)
        inspect(lambda p,s:cap(p,s,a))
