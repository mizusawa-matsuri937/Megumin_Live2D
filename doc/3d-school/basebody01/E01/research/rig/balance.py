"""Compute volume centroid and support projection of the E01 quad body only."""
from pathlib import Path
import numpy as np
import hashlib,json,sys
here=Path(__file__).resolve().parent
E=here.parents[1]

def hull(xy):
    p=np.unique(xy,axis=0)
    def cross(a,b,c):
        x,y=b-a;u,v=c-a
        return x*v-y*u
    def half(p):
        q=[]
        for a in p:
            while len(q)>1 and cross(q[-2],q[-1],a)<=0:q.pop()
            q.append(a)
        return q[:-1]
    return np.array(half(p)+half(p[::-1]))

def sha(v):
    return hashlib.sha256(np.ascontiguousarray(v).view(np.uint8)).hexdigest()

def stats(data):
    v,f=data['body_v'],data['body_f']
    a,b,c=v[f].astype(float).transpose(1,0,2)
    w=(a*np.cross(b,c)).sum(1)/6
    vol=w.sum(); ctr=(w@(a+b+c))/(4*vol)
    shift=v.mean(0)
    w2=((a-shift)*np.cross(b-shift,c-shift)).sum(1)/6
    ctr2=(w2@(a+b+c+shift))/(4*w2.sum())
    assert vol>0 and abs(w2.sum()-vol)<1e-10 and np.linalg.norm(ctr-ctr2)<1e-10
    zz=float(v[:,2].min()); eps=1e-5
    sole=v[v[:,2]<=zz+eps]
    h=hull(sole[:,:2])
    edge=np.roll(h,-1,axis=0)-h
    lengths=np.linalg.norm(edge,axis=1)
    inward=np.c_[-edge[:,1],edge[:,0]]/lengths[:,None]
    margin=((ctr[:2]-h)*inward).sum(1)
    return dict(coordinates_sha256=sha(v),triangles_sha256=sha(f),triangles=len(f),
          signed_volume_BU3=float(vol),centroid_BU=ctr.tolist(),
          recenter_error_BU=float(np.linalg.norm(ctr-ctr2)),ground_Z=zz,
          contact_threshold_BU=eps,near_ground_vertices=len(sole),
          contact_hull_BU=h.tolist(),min_inward_distance_BU=float(margin.min()),
          positive_inward_test=bool(margin.min()>0),
          x_extent_BU=[float(h[:,0].min()),float(h[:,0].max())],
          y_extent_BU=[float(h[:,1].min()),float(h[:,1].max())])
if __name__=='__main__':
    d={k:stats(np.load(E/f'work/support_{k}.npz')) for k in ('K','S')}
    d['method']='仅用封闭的细分 2 身体层，按相同密度积分。双足最低点上方 0.00001 BU 内的顶点投影到水平面后取凸包。标记为该身体层的体积形心，不含头、上颈插头、双手、衣物及配件。没有测量真实质量。'
    (here/'balance.json').write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n')
    for k in ('K','S'):
        print(k,d[k]['signed_volume_BU3'],d[k]['centroid_BU'],d[k]['min_inward_distance_BU'])
