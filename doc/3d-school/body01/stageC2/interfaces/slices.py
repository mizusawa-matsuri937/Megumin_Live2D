"""C01 cross sections. Only mapped vertex/faces data and projected polylines are read."""
import numpy as np
from pathlib import Path
import sys
D=Path(__file__).resolve().parent
SRC=D.parents[1]/"stageC"/"src"
sys.dont_write_bytecode=True
sys.path.insert(0,str(SRC))
from finger_check import mapped_arrays, INPUT

def load():
    vert,F,T,_=mapped_arrays()
    P=(vert[:,[0,2,1]].astype(float)+T[[0,2,1]])*[1,-1,1]
    return P,F
def unit(v):
    return np.asarray(v)/np.linalg.norm(v)
class Cutter:
    def __init__(self, points, faces, normal=(0.,0.,1.), orig=(0,0,0)):
        self.P=points
        self.F=faces
        self.orig=np.asarray(orig,dtype=float)
        self.n=n=unit(normal)
        self.u=u=unit(np.array([1.,0.,0.])-n*n[0])
        self.v=np.cross(n,u)
        self.frame=np.array([u,self.v,n])
        self.s=points@n - n@self.orig
        self.lo=np.minimum(np.minimum(self.s[faces[:,0]],self.s[faces[:,1]]),self.s[faces[:,2]])
        self.hi=np.maximum(np.maximum(self.s[faces[:,0]],self.s[faces[:,1]]),self.s[faces[:,2]])
    def loops(self,s):
        # A consistent, much smaller-than-voxel shift avoids coincident vertices.
        k=s+1.53e-10
        faces=self.F[(self.lo<=k)&(self.hi>k)]
        if len(faces)==0: return []
        g=self.s[faces] > k
        i,j=np.nonzero(g!=g[:,[1,2,0]])
        a=faces[i,j]
        b=faces[i,(j+1)%3]
        a,b=np.where(g[i,j],a,b),np.where(g[i,j],b,a)
        interp=(k-self.s[a])/(self.s[b]-self.s[a])
        coords=self.P[a]+(self.P[b]-self.P[a])*interp[:,None]
        # Exact float64 coordinates suffice for seams after orienting both endpoints.
        unique,indices=np.unique(coords,axis=0,return_inverse=True)
        seg=indices.reshape(-1,2)
        links={}
        for a,b in seg.tolist():
            if a==b:continue
            links.setdefault(a,[]).append(b)
            links.setdefault(b,[]).append(a)
        if any(len(v)!=2 for v in links.values()):raise ValueError(f"nonclosed section at {s}, cannot use as a perimeter")
        uv=(unique-self.orig)@self.frame[:2].T
        out=[]
        while links:
            i=next(iter(links))
            path=[i];last=-1
            while True:
                j,k2=links.pop(i)
                last,i=i,(k2 if j==last else j)
                if i==path[0]:break
                path.append(i)
            if len(path)<3:continue
            q=uv[path]
            r=np.roll(q,-1,axis=0)
            d=q[:,0]*r[:,1]-q[:,1]*r[:,0]
            a=d.sum()*.5
            if abs(a)<1e-11:continue
            center=(d[:,None]*(q+r)).sum(axis=0)/(6*a)
            world=self.orig+s*self.n+center@self.frame[:2]
            out.append(dict(center=center,world=world,span=np.ptp(q,axis=0),area=abs(a),perimeter=np.linalg.norm(q-r,axis=1).sum(),q=q))
        return sorted(out,key=lambda c:-c['area'])
def info(loops,threshold=10):
    return ' / '.join('%d[%s](%s)'%(l['area']*1e6,','.join('%.1f'%i for i in l['world']*1000),','.join('%.1f'%i for i in l['span']*1000)) for l in loops if l['area']*1e6>=threshold)
