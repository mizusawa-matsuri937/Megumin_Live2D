"""Identify each D02 cheek lock by the connected component growing from its lowest point."""
from pathlib import Path
import numpy as np

ROOT=Path(__file__).resolve().parent
WORK=ROOT.parents[1]/'work'

def components(parent,a,b):
    for k in range(256):
        x=parent[a]; y=parent[b]
        edges=x!=y
        if not np.any(edges):break
        x=x[edges];y=y[edges]
        a=np.minimum(x,y);b=np.maximum(x,y)
        np.minimum.at(parent,b,a)
        while True:
            up=parent[parent]
            if np.array_equal(up,parent):break
            parent=up
    else:raise RuntimeError('nonconvergent component labels')
    return parent

def connect(v,f,thresholds):
    valid=np.flatnonzero(v[:,2]<max(thresholds));q=v[valid]
    remap=np.full(len(v),-1,np.int32);remap[valid]=np.arange(len(q),dtype=np.int32)
    faces=remap[f[(v[:,2]<max(thresholds))[f].all(1)]]
    data=np.ascontiguousarray(q);data[data==0]=0
    u,first,inverse=np.unique(data.view(('V',data.itemsize*3)).ravel(),return_index=True,return_inverse=True)
    labels=np.arange(len(u),dtype=np.int32)
    zmax=q[faces,2].max(1);zlow=-1
    seeds=[inverse[np.where(k*q[:,1]>0,q[:,2],np.inf).argmin()] for k in (-1,1)]
    for z in thresholds:
        t=inverse[faces[(zmax<z)&(zmax>=zlow)]]
        labels=components(labels,t[:,0],t[:,1])
        labels=components(labels,t[:,0],t[:,2])
        zlow=z
        r=[]
        for seed in seeds:r.append(valid[labels[inverse]==labels[seed]])
        yield z,r

def load():
    with np.load(WORK/'head.npz') as h:
        return h['v'],h['f'],h['ids'],h['matrix']
if __name__=='__main__':
    v,f,ids,m=load()
    for z,rr in connect(v,f,np.arange(.345,.56,.005)):
        print('%.3f'%z,*[(len(part),np.round(v[part].min(0),4).tolist(),np.round(v[part].max(0),4).tolist()) for part in rr])

