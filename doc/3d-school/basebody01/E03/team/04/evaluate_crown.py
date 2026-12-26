from lab import *
from crown import delta,axis_gain
def gain(tr,side):
    v=point('elbow.'+side)-point('shoulder.'+side)
    return axis_gain(R.from_quat(tr[0][-1]).apply(v/length(v)),side)

def compare():
    for label,surf in zip(('skin','shirt'),surface('L')):
        v,f=surf['v'],surf['f'];ids,d=delta(v,'L')
        w=np.stack(list(shoulder.weights(v,'L').values()),1)
        for plane,angle in [('side',45),('side',70),('side',90),('side',120),('side',145)]:
            tr=pose('L',plane,angle)
            amp=gain(tr,'L')
            repaired=v.copy();repaired[ids]+=amp*d
            old=deform(v,w,tr)
            new=deform(repaired,w,tr)
            if angle==90:
                for q in old,new:
                    x,y,z=q.T*1000;h=z+.14*(x-45.)
                    hs=np.array([h[np.abs(y-u)<3.].max() for u in np.arange(81.,160,4.)])
                    print(label,np.round(hs,2))
            r,_=dq(*tr,w[f].mean(1))
            n=r.apply(normal(v,f));m=normal(new,f)
            dots=(m*n).sum(1)/(length(m)*length(n))
            print(plane,angle,label,'gain',round(amp,3),'minDot',round(dots.min(),3))
if __name__=='__main__':compare()
