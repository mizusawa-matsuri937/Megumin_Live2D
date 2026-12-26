from regions import *
import json,tempfile,sys
tempfile.tempdir=str(ROOT)
sys.dont_write_bytecode=True
A01=ROOT.parents[2]/'assembly01'
sys.path.insert(0,str(A01/'research/collision'))
from run import body,Mesh,compact

M=np.array(json.loads((WORK.parent/'records/transforms.json').read_text())['fit'])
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
    vlist=[];flist=[];count=0
    for i in [1,*range(6,19)]:
        with np.load(WORK/('body%02d.npz'%i)) as d:
            v,f,m=d['v'],d['f'],d['mat']
            if i==1:f=f[m!=22]
            mask=(abs(v[:,1])<.094)&(v[:,2]>.795)&(v[:,0]>.009)
            v,f=compact(v,f[mask[f].any(1)])
            if len(v):
                vlist.append(v);flist.append(f+count);count+=len(v)
    return np.vstack(vlist),np.vstack(flist)
def need(w,f,labels):
    v2,f2=garment()
    p1=Mesh(*compact(w,f[(labels[f]!=0).all(1)]));p2=Mesh(v2,f2)
    overall,gaps=p1.xgap(p2,per_face=True)
    centres=v2[f2].mean(1)
    print(overall)
    for z in np.arange(.815,.9505,.005):
        vals=[]
        for side in [-1,1]:
            ix=np.where((abs(centres[:,2]-z)<.0025)&(centres[:,1]*side>0)&(gaps<1))[0]
            if not len(ix):vals.append('    -')
            else:
                i=ix[gaps[ix].argmin()]
                vals.append('%6.2f [%5.2f %5.2f]'%(gaps[i]*1000,centres[i,0]*1000,centres[i,1]*1000))
        print('z%5.1f / d%5.1f '%(z*1e3,(.9505-z)*1e3),*vals)
if __name__=='__main__':
    v,f,ids,m,labels=get()
    print(M)
    need(to_body(v),f,labels)

