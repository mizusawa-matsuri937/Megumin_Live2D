"""High abduction shoulder contour experiments, local frame fit."""
from lab import *
from shoulder import _ease as e,_split

def mapped(p,side,angle,target='B'):
    tr=pose(side,'side',angle)
    w=np.stack(list(shoulder.weights(p,side).values()),1)
    w0=np.stack(list(shoulder.analytic(p,side).values()),1)
    r,t=dq(*tr,w)
    q=r.apply(p)+t
    h=deform(p,w0,tr)
    return q,h,r
if __name__=='__main__':
 for kind,d in zip(('skin','shirt'),surface('L')):
    p=d['v'];q,b,r=mapped(p,'L',143);x,y,z=q.T*1e3
    print(kind)
    for u in np.arange(46.,180.,5.):
        mask=np.flatnonzero((np.abs(y-u)<2.5)&(np.abs(x-30.)<8)&(z>774))
        if not len(mask):continue
        i=mask[z[mask].argmin()]
        print(u,'source',np.round(p[i][1:]*1e3,1),'C',np.round(q[i][1:]*1e3,1),'B',np.round(b[i][1:]*1e3,1))
