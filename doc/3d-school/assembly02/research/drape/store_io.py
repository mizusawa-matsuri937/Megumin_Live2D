"""A02 authorized local data only. Reuse D02 component selection and the A01 BVH engine."""
from pathlib import Path
import numpy as np,json,tempfile,sys,hashlib,csv
ROOT=Path(__file__).resolve().parent
A=ROOT.parents[1];WORK=A/'work'
sys.dont_write_bytecode=True
sys.path.insert(0,str(ROOT.parent/'locks'))
from regions import load,connect
sys.path.insert(0,str(A.parent/'assembly01/research/collision'))
tempfile.tempdir=str(ROOT)
from run import Mesh,compact
M=np.array(json.loads((A/'records/transforms.json').read_text())['fit'])
S=M[0,0]
def to_body(v):return v@M[:3,:3].T+M[:3,3]
def to_d02(v):return (v-M[:3,3])@np.linalg.inv(M[:3,:3]).T
def get():
    v,f,ids,m=load()
    z,rr=next(connect(v,f,[.405]))
    labels=np.zeros(len(v),dtype='i1')
    for i,part in zip([-1,1],rr):labels[part]=i
    return v,f,ids,m,labels
def garment():
    vlist=[];flist=[];count=0; objs=[]
    for i in [1,*range(6,19)]:
        with np.load(WORK/('body%02d.npz'%i)) as d:
            v,f,m=d['v'],d['f'],d['mat']
            if i==1:f=f[m!=22]
            mask=(abs(v[:,1])<.094)&(v[:,2]>.795)&(v[:,0]>.009)
            v,f=compact(v,f[mask[f].any(1)])
            if len(v):
                vlist.append(v);flist.append(f+count);count+=len(v)
                objs.append(np.full(len(f),i,dtype=np.uint8))
    return np.vstack(vlist),np.vstack(flist),np.concatenate(objs)
def patch(v,f,ids,m,labels,res):
    c=np.flatnonzero(np.any(v!=res,axis=1))
    assert np.all(labels[c]!=0) and np.max(v[c,2])<.40
    a=np.flatnonzero(np.any((v!=res).any(axis=1)[f],axis=1))
    fi=np.load(WORK/'head.npz')['fi']
    assert np.all(np.load(WORK/'head_hair.npy')[a]==1)
    co=(res[c].astype(float)-m[:3,3]).astype('f')
    return dict(ids=ids[c],co=co,v=res[c],fi=fi[a],labels=labels[c])
