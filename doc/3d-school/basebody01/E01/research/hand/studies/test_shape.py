from pathlib import Path
import numpy as np,sys,time
here=Path(__file__).resolve().parent
E=here.parents[2]
sys.path.insert(0,str(E/'src'))
import prefit as m
from PIL import Image,ImageDraw
data=np.load(E/'work/hand.npz')

def dist(Q,c=m.CENTER,u=m.AXIS):
    n=u/np.linalg.norm(u)
    return np.linalg.norm(np.cross(Q-c,n),axis=-1)
def jac(P,t=1.,eps=1.e-6):
    table=m._path(t)
    pts=P[P[:,2]<.535].astype(float)
    d=np.stack([m._move(pts+r,table,t)-m._move(pts-r,table,t) for r in np.eye(3)*eps],axis=1)/(2*eps)
    det=np.linalg.det(d)
    print('det',np.round(np.quantile(det,[0,.0005,.01,.5,.99,.9995,1]),4),'neg',(det<0).sum(),'of',len(det))
    if (det<0).any():print('box',pts[det<0].min(0),pts[det<0].max(0),pts[np.argmin(det)])
    return pts,det
def measure(P,Q):
    R=dist(Q)
    print('rod nearest',R.min().round(5),'at',P[np.argmin(R)].round(4),'to',Q[np.argmin(R)].round(4))
    for a,b in zip([-.19,-.11,-.049,.016,.091],[-.11,-.049,.016,.091,.19]):
        mask=(P[:,1]>=a)&(P[:,1]<b)
        print('y',a,b,'|',end=' ')
        for v,w in zip([.0,.115,.175,.220,.27,.330,.380,.435],[.115,.175,.22,.27,.33,.38,.435,.51]):
            f=mask&(P[:,2]>=v)&(P[:,2]<w)
            if f.any():print('%4d'%round(R[f].min()*1000),end='')
            else:print(' '*4,end='')
        j=np.flatnonzero(mask)[np.argmin(R[mask])]
        print(' |',P[j].round(4),Q[j].round(4))
def visual(P,Q,info,name='diagnostic'):
    colors=np.array([[186,142,63],[183,83,47],[138,55,113],[54,114,152],[100,163,29]],dtype='uint8')
    x,y,z=P.T
    labels=np.searchsorted([-.11,-.049,.016,.091],y)
    C=colors[labels]
    center=np.asarray(info['center']);u=np.asarray(info['axis']);r=info['radius']
    S=480
    res=Image.new('RGB',(S*3,S*3),'white')
    for i,axis in enumerate([1,1,1,1,1,1,1,2,0]):
        sel=labels==i-1 if i in range(1,6) else np.ones(len(P),bool)
        a=Q[sel];c=C[sel].astype(float)
        if i==6:
            k=P[:,2]<.30
            a=Q[k]
            c=C[k].astype(float)
        sig=-1 if axis==0 else 1
        o=np.argsort(a[:,axis]*sig)
        a=a[o];c=c[o]
        axes=[k for k in range(3) if k!=axis]
        ctr=np.array([-.065,0,.30])[axes]
        pix=1000.
        def proj(b):
            return np.round((b[...,axes]-ctr)*[pix,-pix]+S/2).astype(int)
        xy=proj(a)
        keep=((xy>=2)&(xy<S-2)).all(1)
        xy=xy[keep];c=c[keep]
        k=Image.new('RGB',(S,S),(241,244,245))
        draw=ImageDraw.Draw(k)
        if axis==1:
            yref=-.015 if i<1 or i>5 else [-.143,-.081,-.015,.055,.129][i-1]
            pp=proj(center+u*((yref-center[1])/u[1]))
            draw.ellipse([tuple(pp-r*pix),tuple(pp+r*pix)],fill=(146,192,198))
        pixs=np.array(k)
        I,J=xy.T
        for dx,dy in [(-1,0),(0,-1),(1,0),(0,1),(0,0)]:
            pixs[J+dy,I+dx]=c
        k=Image.fromarray(pixs)
        draw=ImageDraw.Draw(k)
        for j,(digit,points) in enumerate(info['joints'].items()):
            if j<2 or i in range(1,6) and i!=j-1:continue
            p=proj(np.array(points))
            draw.line(list(map(tuple,p)),fill=(28,28,28),width=1)
            for pt in p:draw.ellipse([tuple(pt-3),tuple(pt+3)],fill='white')
        res.paste(k,((i%3)*S,(i//3)*S))
    res.save(here/(name+'.png'))
if __name__=='__main__':
    P=np.vstack([data['H'][::19],data['G'][::6]])
    pose=sys.argv[1] if len(sys.argv)>=2 else 'rod'
    Q,_,info=m.deform(P,np.zeros((0,3)),pose)
    jac(P,1 if pose=='rod' else .46)
    measure(P,Q)
    visual(P,Q,info)
