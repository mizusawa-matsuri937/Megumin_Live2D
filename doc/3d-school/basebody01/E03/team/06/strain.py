"""Original triangle IDs, signed flux delta and principal surface strains."""
import hashlib, json, resource, sys, time
import numpy as np
from full import *
from trial import assess

def summarize(v,tids):
    q=np.percentile(v,[.1,1.,50.,99.,99.9])
    return dict(min=float(v.min()),min_id=int(tids[v.argmin()]),
                p001=float(q[0]),p01=float(q[1]),median=float(q[2]),
                p99=float(q[3]),p999=float(q[4]),max=float(v.max()),max_id=int(tids[v.argmax()]))
def dot(a,b):return np.einsum('ij,ij->i',a,b)

def stretch(v,w,f,tids):
    # For the open hand, implicit closure is a fan to a static proximal seam
    # point. This compares relative volumes for the same cut topology only.
    pivot=np.array(N01['joints']['seam.L']['xyz'])
    vs=np.zeros(2);area=np.zeros(2)
    vals=np.zeros((3,len(f)),dtype='f')
    for start in range(0,len(f),70000):
        block=slice(start,start+70000)
        tri=f[block]
        G=[]
        for i,p in enumerate([v,w]):
            a,b,c=p[tri.T].astype(float)
            e=b-a;g=c-a
            n=np.cross(e,g)
            vs[i]+=dot(n,a-pivot).sum()/6.
            ds=dot(n,n)
            area[i]+=np.sqrt(ds).sum()*.5
            G.append([dot(e,e),dot(e,g),dot(g,g),ds])
        A,B,C,det=G[0]
        X,Y,Z,det2=G[1]
        trace=(A*Z+C*X-2*B*Y)/det
        ratio=det2/det
        high=(trace+np.sqrt(np.maximum(trace*trace-4*ratio,0)))*.5
        low=ratio/np.maximum(high,1.e-30)
        vals[:,block]=[np.sqrt(low),np.sqrt(high),np.sqrt(ratio)]
    return dict(volume_signed_BU3=vs.tolist(),volume_ratio=float(vs[1]/vs[0]),
                area_ratio=float(area[1]/area[0]),zero_areas=int((vals[2]==0).sum()),
                smin=summarize(vals[0],tids),smax=summarize(vals[1],tids),areal=summarize(vals[2],tids))
def run():
    records={}
    published=hands._fields
    for candidate,pose,t in [('A','fist',1.),('LBS','fist',1.),('B','fist',1.),('B','half',1.),
                              ('B','index',1.),('C','key_rod',1.),('C','linear_rod',.5),('C','half_rod',.5)]:
        hands._fields=original_fields if candidate=='A' else published
        label=f'{candidate}_{pose}_{int(t*100)}'
        records[label]={}
        for part in ['hand','glove']:
            subject=part+'L'
            start=time.perf_counter()
            p=get(subject)
            q=points(part,'L',pose,t,candidate)
            report=stretch(p,q,get(subject,'f'),get(subject,'faces'))
            if candidate!='C':
                report['sampled_jacobian']=assess(p[::37], 'L',pose,t,candidate=='LBS')
            report['seconds']=time.perf_counter()-start
            report['peak_MiB']=peak()
            records[label][part]=report
            print(label,part,'vol',report['volume_ratio'],'s99',report['smax']['p99'],'peak',peak(),flush=True)
            del p,q
            gc.collect()
        (HERE/'strain.json').write_text(json.dumps(records,indent=2)+'\n')
    hands._fields=published
if __name__=='__main__':run()
