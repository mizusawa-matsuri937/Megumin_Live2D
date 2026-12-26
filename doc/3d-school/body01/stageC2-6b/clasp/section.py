from pathlib import Path
import numpy as np, json
D=Path(__file__).resolve().parent
B=D.parents[1]
OLD=B/'stageC2-5'/'records'
VIEWS=B/'stageC2-6'/'records'/'C25C_1.json'
def load(key):
    return np.load((D if key=='bridge' else OLD)/(key+'.npz'))
def obj(key,axes=(0,2)):
    d=load(key);q=d['verts'].astype(float)*1e3
    return q[d['faces']][:,:,axes]
def vertical(lines,s):
    m=(lines[:,:,0].min(1)<=s)&(lines[:,:,0].max(1)>s)
    seg=lines[m];x=seg[:,:,0]
    a,b=np.where((x>s)!=(x[:,[1,2,0]]>s))
    u=seg[a,b];v=seg[a,(b+1)%3]
    k=(s-u[:,0])/(v[:,0]-u[:,0])
    ends=(u[:,1]+k*(v[:,1]-u[:,1])).reshape(-1,2)
    if not len(ends):return []
    mins=ends.min(1);maxs=ends.max(1)
    ix=mins.argsort();l=mins[ix];r=np.maximum.accumulate(maxs[ix])
    di=np.r_[0,np.flatnonzero(l[1:]>r[:-1]+1e-7)+1,len(l)]
    return np.array([[l[a],r[b-1]] for a,b in zip(di,di[1:])])
if __name__=='__main__':
    parts={k:obj(k) for k in ['seat','bridge','tailR','tailL']}
    for x in np.arange(103.75,107.45,.15):
        print("%.2f"%x,'/'.join(' '.join('[%.3f,%.3f]'%(a,b) for a,b in vertical(p,x) if b>835) for p in parts.values()))

