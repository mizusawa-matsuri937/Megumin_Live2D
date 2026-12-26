"""Small section-based clearance test using rigid transformation of the sleeve silhouette."""
import sys
sys.dont_write_bytecode=True
from slices import Cutter, load
from measure import gap,contains,clean
import numpy as np
import json

def crossings(q,r):
    # Compare both polygons by testing pairs of straddling edges.
    counts=0
    R=np.roll(r,-1,axis=0)
    rmin=np.minimum(r,R)
    rmax=np.maximum(r,R)
    Q=np.roll(q,-1,axis=0)
    qmin=np.minimum(q,Q)
    qmax=np.maximum(q,Q)
    def signs(u,v,w):
        m=v-u; n=w-u
        return m[:,0]*n[:,1]-m[:,1]*n[:,0]
    for start in range(0,len(q),192):
        stop=start+192
        idx=np.nonzero(((rmax>=qmin[start:stop].min(0))&(rmin<=qmax[start:stop].max(0))).all(axis=1))[0]
        if len(idx)==0: continue
        a,b=np.nonzero(((rmax[idx][None,:,:]>=qmin[start:stop,None,:])&(rmin[idx][None,:,:]<=qmax[start:stop,None,:])).all(axis=2))
        i=start+a; j=idx[b]
        matches=(signs(q[i],Q[i],r[j])*signs(q[i],Q[i],R[j])<0)&(signs(r[j],R[j],q[i])*signs(r[j],R[j],Q[i])<0)
        counts+=np.count_nonzero(matches)
    return int(counts)

def evaluate(points,faces,draw):
    out={}
    angles=[0,3,5,7,8,10,12]
    stations=[.740,.695,.640]
    fixed=Cutter(points,faces)
    trunk={z:fixed.loops(z)[0] for z in stations}
    del fixed
    for side,name in [(-1,'R'),(1,'L')]:
        origin=np.array([.03,.078*side,.88])
        out[name]={}
        for angle in angles:
            t=np.deg2rad(-side*angle)
            normal=[0,np.sin(t),np.cos(t)]
            cutter=Cutter(points,faces,normal,origin)
            out[name][angle]={}
            for z in stations:
                mask=[l for l in cutter.loops(z-origin[2]) if side*l['world'][1]>.11]
                assert len(mask)>0 and mask[0]['area']>.003
                arm=dict(q=mask[0]['q']+origin[:2])
                body=trunk[z]
                n=crossings(arm['q'],body['q'])
                assert n%2==0, (side,angle,z,n)
                if n==0:
                    assert not contains(body['q'],arm['q'][0]) and not contains(arm['q'],body['q'][0])
                out[name][angle][round(z*1000)]={'intersections':n,'clearance':0 if n else gap(arm,body)['clearance']}
                if z==.64 and angle in [0,5,7]:
                    key='s'+str(angle)
                    if key not in draw: draw[key]=dict(lines=[clean(body['q'])])
                    draw[key]['lines'].append(clean(arm['q']))
            if angle in [5,7]:
                cases=[]
                for z0 in [.870,.880,.890]:
                    for ys in [.073,.078,.083]:
                        pivot_move=np.array([0,ys*side-origin[1],z0-origin[2]])
                        k=.64-z0+pivot_move@cutter.n
                        l=next(l for l in cutter.loops(k) if l['world'][1]*side>.11)
                        q=l['q']+origin[:2]+pivot_move[:2]-pivot_move@cutter.frame[:2].T
                        n=crossings(trunk[.64]['q'],q)
                        cases.append(dict(shoulder=clean(origin+pivot_move),crossings=n))
                out[name][angle][640]['pivot_sensitivity']=cases
            del cutter
    return out

if __name__=='__main__':
    p,f=load()
    print(json.dumps(evaluate(p,f,{}),indent=1))
