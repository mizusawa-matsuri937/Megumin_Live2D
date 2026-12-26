"""Direct AABB distance and contact tests. Only writes the transient executable inside this directory."""
from pathlib import Path
import os,struct,tempfile,subprocess,sys,hashlib,json
import numpy as np
sys.dont_write_bytecode=True
D=Path(__file__).resolve().parent
ROOT=D.parents[1]
BODY=ROOT.parent
sys.path.insert(0,str(BODY/'stageC2-3b/qa/mesh'))
from verify import Mesh,sha
import exact
exact.D=D
from check import adjacency

class Engine:
    def __init__(self):
        self.tmp=tempfile.TemporaryDirectory(dir=D)
        tmp=Path(self.tmp.name)
        header=exact.source.read_text()
        assert hashlib.sha256(header.encode()).hexdigest()=='c57e0683f6454fc86454f787913bdb4fde078944d8c439a66e5f9509f10df570'
        s=header[header.index('using std::array;'):header.index('struct Node')]
        s=s.replace('using Pt=array<int32_t,3>;','using Pt=array<int64_t,3>;')
        s=s.replace('using V=array<i64,3>;','using V=array<i128,3>;')
        s=s.replace('i64 l=cross','i128 l=cross')
        (tmp/'sat.hpp').write_text(s)
        self.app=str(tmp/'compare')
        subprocess.run(['clang++','-std=c++20','-O3','-I',str(tmp),str(D/'clearance.cpp'),'-o',self.app],
                       env={**os.environ,'TMPDIR':str(tmp)},check=True)
    def __enter__(self):return self
    def __exit__(self,*a):self.tmp.cleanup()

    def collide(self,first,second,only=False):
        with subprocess.Popen([self.app]+(['only'] if only else []),cwd=self.tmp.name,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
            for obj in [first,second]:
                proc.stdin.write(struct.pack('<II',len(obj.p),len(obj.f)))
                for x in [obj.p,obj.f]:proc.stdin.write(memoryview(x).cast('B'))
            proc.stdin.close()
            b=proc.stdout.read()
            assert proc.wait()==0
        c=np.frombuffer(b,dtype='<u8',count=5)
        n=struct.unpack_from('<I',b,40)[0]
        which=np.frombuffer(b,dtype='<i4',offset=44,count=n*3).reshape(n,3)
        d2,i,j,*xy=struct.unpack_from('<dii6d',b,44+12*n)
        out=dict(test=[first.name,second.name],faces_examined=[len(first.f),len(second.f)],bbox_pairs=int(c.sum()),
                 touch=int(c[2]),coplanar_overlap=int(c[3]),crossings=int(c[4]),contact_pairs=int(c[1:].sum()))
        if n:
            out['min_gap_BU']=0.
            out['stored_witness_count']=n
            out['involved']=[first.group(which[:,0]),second.group(which[:,1])]
            out['examples']=[]
            keys=np.linspace(0,n-1,min(n,12),dtype=int)
            for a,b,k in which[keys]:
                lo=np.maximum(first.p[first.f[a]].min(0),second.p[second.f[b]].min(0))
                hi=np.minimum(first.p[first.f[a]].max(0),second.p[second.f[b]].max(0))
                out['examples'].append(dict(near=((lo+hi)/2).tolist(),faces=[first.ident(a),second.ident(b)],type=int(k)))
        elif not only:
            assert np.isfinite(d2)
            assert abs(np.linalg.norm(np.subtract(xy[:3],xy[3:]))-np.sqrt(d2))<1e-12
            out.update(min_gap_BU=float(np.sqrt(d2)),closest_pair=[first.ident(i),second.ident(j)],points=[xy[:3],xy[3:]])
        return out

class Object:
    def __init__(self,name,points,faces,ids=None,zone=None):
        self.name=name
        self.p=np.ascontiguousarray(points,dtype='<f4')
        self.f=np.ascontiguousarray(faces,dtype='<i4')
        self.ids=ids
        self.zone=zone
        assert self.p.shape[1:]==(3,) and self.f.shape[1:]==(3,)
        assert self.f.min()>=0 and self.f.max()<len(self.p) and np.isfinite(self.p).all()
        if ids is not None:assert len(ids)==len(faces)
        if zone is not None:assert len(zone)==len(faces)
    def ident(self,i):
        return dict(face=int(i if self.ids is None else self.ids[i]),zone=int(self.zone[i]) if self.zone is not None else None)
    def group(self,indices):
        x=np.unique(indices)
        box=self.p[np.unique(self.f[x])]
        out=dict(count=len(x),xyz_min=box.min(0).tolist(),xyz_max=box.max(0).tolist())
        if self.zone is not None:out['zones']={str(k):int(v) for k,v in zip(*np.unique(self.zone[x],return_counts=True))}
        return out
    def subset(self,mask,drop_flat=False):
        j=np.flatnonzero(mask)
        if drop_flat:
            parts=[]
            for k in range(0,len(j),200000):
                u=j[k:k+200000]
                a,b,c=self.p[self.f[u].T].astype(float)
                parts.append(u[(np.cross(b-a,c-a)!=0).any(1)])
            j=np.concatenate(parts)
        if len(j)==0:return None
        ids=self.ids[j] if self.ids is not None else j
        zone=None if self.zone is None else self.zone[j]
        used,inv=np.unique(self.f[j].ravel(),return_inverse=True)
        return Object(self.name,self.p[used],inv.reshape(-1,3),ids,zone)
    def placed(self,side,matrix):
        pts=self.p.astype(float)@matrix[:3,:3].T+matrix[:3,3]
        return Object(self.name+'_'+side,pts,self.f,self.ids,self.zone)

def smoke():
    tri=np.array([[0,1,2]])
    points=np.array([[0,0,0],[2,0,0],[0,2,0]],float)
    a=Object('a',points,tri)
    with Engine() as e:
        for b,d,kind in [
            (points+[.1,.2,1],1.,None),
            (points+[.1,.2,0],0.,'coplanar_overlap'),
            (points+[2.,0.,0.],0.,'touch'),
            ([[.1,.1,1],[.1,.1,-1],[.5,.6,0]],0.,'crossings'),
            ([[1.,-1.,.01],[1.,.5,.01],[1.,.4,2]],.01,None),
            ([[1.5,1.5,0],[3,1.5,1],[1.5,3,1]],np.sqrt(.5),None)]:
            r=e.collide(a,Object('b',b,tri))
            assert abs(d-r['min_gap_BU'])<1.e-8 and (not kind or r[kind]==1),r
    print('Synthetic separated, point-touch, coplanar and crossing cases passed')
if __name__=='__main__':smoke()

