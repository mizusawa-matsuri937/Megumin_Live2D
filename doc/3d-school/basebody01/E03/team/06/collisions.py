"""Search for nonadjacent skin proximity before evaluating actual triangles."""
from study import *
from trial import *
def close(side='L',pose='fist',strength=1.,stride=25,with_glove=True):
    hp=get('hand'+side)[::stride]
    p=hp
    if with_glove:p=np.vstack((p,get('glove'+side)[::stride]))
    q=deform(p,side,pose,strength)[0]
    hq=q[:len(hp)]
    gq=q[len(hp):]
    u=local(p,side)
    x,y,z=u.T
    labels=np.searchsorted([-.11,-.047,.019,.091],y)
    labels[(z>.43)|((labels!=4)&(z>.341))]=5
    names=DIGITS+('base',)
    out={}
    for i in range(6):
        a=np.flatnonzero(labels==i)
        t=cKDTree(q[a])
        for j in range(i+1,6):
            b=np.flatnonzero(labels==j)
            dist,near=t.query(q[b],k=1,distance_upper_bound=.003)
            cand=np.flatnonzero(dist<.003)
            if not len(cand):continue
            x1=a[near[cand]]
            x2=b[cand]
            sep=np.linalg.norm(p[x1]-p[x2],axis=1)
            ix=np.flatnonzero(sep>.004)
            if not len(ix):continue
            idx=ix[np.argmin(dist[cand[ix]])]
            out[names[i]+'-'+names[j]]=dict(dist=float(dist[cand[idx]]),count=int((dist[cand[ix]]<.0001).sum()),
                    points=local(p[[x1[idx],x2[idx]]],side).round(4).tolist())
    return out

if __name__=='__main__':
    for pose in sys.argv[1:] or ['half','fist','thumb','index','rod']:
        out=close(pose=pose)
        print(pose,[(k,round(v['dist']*1e3,3),v['count'],v['points']) for k,v in out.items() if v['dist']<.0004])
