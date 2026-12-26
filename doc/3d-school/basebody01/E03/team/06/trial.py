"""Finite-difference local skinning deformation checks. No animation rendering."""
import sys
from study import *

def jacobian(p,side,pose,strength=1.,linear=False):
    eps=5.e-7
    q=deform(p,side,pose,strength,linear)[0]
    cols=[]
    for d in np.eye(3)*eps:
        a=deform(p+d,side,pose,strength,linear)[0]
        b=deform(p-d,side,pose,strength,linear)[0]
        cols.append((a-b)*(.5/eps))
    return q,np.stack(cols,axis=-1)

def assess(p,side,pose,strength=1.,linear=False,emit=False):
    q,J=jacobian(p,side,pose,strength,linear)
    det=np.linalg.det(J)
    stretches=np.linalg.svd(J,compute_uv=False)
    neg=np.flatnonzero(det<=0)
    out=dict(n=len(p),det=stats(det),nonpositive=len(neg),min_stretch=stats(stretches[:,2]),max_stretch=stats(stretches[:,0]))
    if emit:
        print(pose,strength,len(neg),round(det.min(),3),np.percentile(stretches[:,0],[99,100]).round(3),local(p[np.argmin(det)],side).round(4),flush=True)
        if len(neg):
            native=local(p[neg],side)
            print('  neg extent',native.min(0).round(4),native.max(0).round(4))
            for k in (-.110,-.047,.020,.091,.16):
                sub=native[abs(native[:,1]-k)<(.018 if k<.09 else .039)]
                if len(sub):print(k,len(sub),sub.min(0).round(4),sub.max(0).round(4))
    return out

if __name__=='__main__':
    side='L'
    stride=int(sys.argv[1]) if len(sys.argv)>1 else 120
    p=np.vstack((get('hand'+side)[::stride],get('glove'+side)[::stride]))
    for pose in sys.argv[2:] or ['relaxed','half','fist','index','thumb','spread','tip','rod']:
        out=assess(p,side,pose,emit=True)
