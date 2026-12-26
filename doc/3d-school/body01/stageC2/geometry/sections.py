"""Intersect triangles with planes, stitching by shared edge identity. No geometric union."""
import json
from pathlib import Path
import numpy as np
from connectivity import D, data

class Geometry:
    def __init__(self):
        _,g,good,p,_=data()
        self.p=p
        self.g=g[good]
        self.basis=None

    def plane(self,normal,offset,u,v,origin=(0.,0.,0.)):
        """Plane n.(p-origin)=offset. Coordinates are projected onto u and v."""
        normal=np.asarray(normal)
        center=np.asarray(origin)
        r=normal@center+offset
        if self.basis!=tuple(normal):
            self.basis=tuple(normal)
            self.depth=self.p@normal
            self.lo=self.depth[self.g[:,0]]
            self.hi=self.lo.copy()
            for i in (1,2):
                t=self.depth[self.g[:,i]]
                np.minimum(self.lo,t,out=self.lo)
                np.maximum(self.hi,t,out=self.hi)
        f=self.g[(self.lo<r)&(self.hi>r)]
        assert len(f)>0
        hi=self.depth[f]>r
        assert not (self.depth[f]==r).any(),"Move plane off a vertex"
        i,j=np.nonzero(hi!=hi[:,[1,2,0]])
        assert np.all(i[::2]==i[1::2]) and len(i)==len(f)*2
        a,b=f[i,j],f[i,(j+1)%3]
        t=(r-self.depth[a])/(self.depth[b]-self.depth[a])
        c=(self.p[a]-center+(self.p[b]-self.p[a])*t[:,None])@np.array([u,v]).T
        key=(np.minimum(a,b).astype(np.uint64)<<32)|np.maximum(a,b)
        order=np.argsort(key)
        a,b=order[::2],order[1::2]
        assert np.array_equal(key[a],key[b])
        assert ((key[a][1:]-key[a][:-1])!=0).all()
        assert np.abs(c[a]-c[b]).max()<1e-12
        adj=np.empty(len(key),dtype=np.int64)
        adj[a]=b;adj[b]=a
        seen=np.zeros(len(key),bool)
        loops=[]
        for start in range(0,len(key),2):
            if seen[start]:continue
            idx=start;path=[]
            while True:
                seen[idx]=seen[idx^1]=True
                path.append(idx)
                idx=adj[idx^1]
                if idx==start:break
                assert not seen[idx]
            path.append(start)
            loops.append(c[path])
        return sorted(loops,key=lambda a:-area(a))

    def horizontal(self,z):
        return self.plane((0.,0.,1.),z,(0.,1.,0.),(1.,0.,0.))

    def side(self,y):
        return self.plane((0.,1.,0.),y,(1.,0.,0.),(0.,0.,1.))

def area(p):
    return abs(np.dot(p[:-1,0],p[1:,1])-np.dot(p[1:,0],p[:-1,1]))*.5

def ray(loops,u):
    result=[]
    for q in loops:
        hit=(q[:-1,0]>u)!=(q[1:,0]>u)
        a,b=q[:-1][hit],q[1:][hit]
        result.extend(a[:,1]+(u-a[:,0])*(b[:,1]-a[:,1])/(b[:,0]-a[:,0]))
    assert len(result)%2==0
    return np.sort(result)[::-1]

