"""Optional static 21-segment guide placement, no Blender or rig edits.

Optimize across A03 and K/S, both sides. Use the original Hermite interpolation
with nonuniform slopes. DP minimizes an upper bound on attachment error. The
selected placement is then checked on *all* attached vertices and triangles.
"""
from fit import hc,Lock,read_surfaces
from pathlib import Path
import json
import numpy as np


def examples():
    g = hc._data()
    for name in ('A03','K','S'):
        fit = None if name=='A03' else json.loads((hc.STUDY/f'sports_{name}.json').read_text())
        for side,sign in hc.SIDES:
            C,R = ((g[side+'_guide'],g[side+'_frames']) if not fit else
                   (np.array(fit[side]['guide_BU']),np.array(fit[side]['frames'])))
            ds = g[side+'_segment_BU']
            sel = g['labels']==sign
            i,t,off = g['interval'][sel].astype(int),g['fraction'][sel,None].astype(float),g['offset_BU'][sel].astype(float)
            yield name,side,ds,C,R,i,t,off


def candidate_costs(max_step=8):
    # A four-knot window determines slopes at j,k. Duplicate terminal knots
    # encode the np.gradient(..., edge_order=2) one-sided endpoint rule.
    rows = []
    for j in range(80):
        for k in range(j+1,min(81,j+max_step+1)):
            for i in range(max(0,j-max_step),max(1,j)):
                for l in range(min(80,k+1),min(81,k+max_step+1)):
                    rows.append((i,j,k,l))
    ids = np.array(rows)
    # Minimize jointly across all six static states with equal importance.
    bound = np.zeros(len(rows))
    for name,side,ds,C,R,idx,t,off in examples():
        values = np.column_stack([C, np.arctan2(-R[:,0,2],R[:,0,0]),np.arctan2(R[:,2,1],R[:,1,1])])
        s = np.r_[0.,ds.cumsum()]
        radius = np.zeros(81)
        for k in (idx,idx+1):
            np.maximum.at(radius,k,np.linalg.norm(off,axis=1))
        i,j,k,l = ids.T
        hj,h,hk = (s[j]-s[i])[:,None],(s[k]-s[j])[:,None],(s[l]-s[k])[:,None]
        a = (values[j]-values[i])/np.maximum(hj,1.e-10)
        b = (values[k]-values[j])/h
        c = (values[l]-values[k])/np.maximum(hk,1.e-10)
        dj,dk = (h*a+hj*b)/(hj+h), (h*c+hk*b)/(h+hk)
        dj[j==0] = (2.*b-dk)[j==0]
        dk[k==80] = (2.*b-dj)[k==80]
        for step in range(1,max_step):
            q = np.minimum(j+step,k)
            tau = (s[q]-s[j])[:,None]/h
            x = (values[j]+tau**2*(3.-2.*tau)*(values[k]-values[j])
                 +h*tau*(1.-tau)*((1.-tau)*dj-tau*dk))
            delta = x-values[q]
            # Triangle inequality bounds both rotation errors for each offset.
            cost = np.linalg.norm(delta[:,:3],axis=1)+radius[q]*np.abs(delta[:,3:]).sum(1)
            np.maximum(bound,cost,out=bound)
    return dict(zip(rows,bound.tolist()))


def choose(cost,n=21,max_step=8):
    states = {(0,0,k):(0.,0.,[0,k]) for k in range(1,max_step+1)}
    for step in range(n):
        options = {}
        for (i,j,k),(mx,su,chain) in states.items():
            remain = n-step-1
            if not (k+remain<=80<=k+max_step*remain): continue
            for l in range(min(80,k+1),min(81,k+max_step+1)):
                c = cost[i,j,k,l]
                row = (max(mx,c),su+c,chain+[l])
                key = (j,k,l)
                if key not in options or row[:2]<options[key][:2]: options[key]=row
        states=options
    score,_,nodes=min(states.values())
    return nodes[:-1],score


def run():
    cost = candidate_costs()
    selected,bound = choose(cost)
    measurements = {}
    report = dict(previous_nodes=list(hc.NODES21),selected_nodes=selected,
                  estimated_upper_bound_BU=bound,static_only=True,
                  method='Use material offset radius and Hermite slope errors in a fixed 21-interval minimax DP with at most 8 original intervals per span. Validate A03 and E01 K/S on both sides. No dynamic claim.',
                  measurements=measurements)
    for name,side,ds,C,R,i,t,offset in examples():
        exact = hc._replay(C,R,i,t,offset)
        errors={}
        for key,nodes in [('previous',hc.NODES21),('selected',selected)]:
            ct,rt = hc._frames21(C,R,ds,nodes)
            approx = hc._replay(ct,rt,i,t,offset)
            err = np.linalg.norm(approx-exact,axis=1)
            errors[key]=dict(max_BU=float(err.max()),p95_BU=float(np.quantile(err,.95)))
        assert errors['selected']['max_BU']<=bound+1.e-12
        if name!='A03':
            lock = Lock(side)
            raw = lock.co.copy()
            raw[lock.move] = lock.co[lock.move].astype(float)+(approx-lock.current)@np.linalg.inv(lock.transform[:3,:3]).T
            x = raw@lock.transform[:3,:3].T+lock.transform[:3,3]
            bvh=hc._geom().Mesh(x,lock.F)
            layers=read_surfaces(hc.ROOT/f'work/support_{name}.npz')
            for label,(v,f) in layers.items():
                record=bvh.check(hc._geom().Mesh(v,f))
                errors['selected'][label]=dict(gap_BU=record['distance_BU'],contact_pairs=record['contacts'])
        measurements[name+'_'+side]=errors
    print(selected,bound)
    for key,errors in measurements.items():
        print(key,errors['previous']['max_BU'],errors['selected']['max_BU'],errors['selected'].get('shirt'))
    return hc._save(hc.STUDY/'sample21.json',report)


if __name__=='__main__':
    run()
