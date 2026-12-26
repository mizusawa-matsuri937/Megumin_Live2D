"""Static checks for the submitted hair fit. Uses only E01 extracts and A02 guides."""
from pathlib import Path
import argparse
import json
import numpy as np
from fit import HEAD,SURFACES,hc,Lock,read_surfaces


def baseline():
    d = np.load(hc.ROOT/'work/shell.npz')
    v,f,material = d['V'],d['F'],d['I']
    v,f = hc._compact(v,f[(material!=22)&(v[:,2]>.79)[f].any(1)])
    target = hc._geom().Mesh(v,f)
    result = {}
    for side,_ in hc.SIDES:
        lock = Lock(side)
        lock.surface(lock.q0,cast=True)
        result[side] = dict(**lock.bvh.check(target),**lock.bvh.xgap(target))
    return hc._save(hc.STUDY/'baseline.json',
        dict(guide_replay=hc.guides_check(),A03_clothing_without_shawl=result,
             note='A03 primary clothing mesh in world coordinates excluding neck material, Z>0.79 on at least one vertex. Separate accessories are excluded.'))


def angles(s,q):
    q = np.vstack([np.zeros((1,2)),q])
    tangent = np.zeros_like(q)
    tangent[1:-1] = .5*(q[2:]-q[:-2])
    x = s*(len(q)-1)
    i = np.clip(np.floor(x).astype(int),0,len(q)-2)
    t = (x-i)[:,None]
    u = 1.-t
    return (1.+2.*t)*u*u*q[i]+(1.+2.*u)*t*t*q[i+1]+u*u*t*tangent[i]-t*t*u*tangent[i+1]


def rotate(v,angle):
    x,y,z = v.T
    p,r = angle.T
    a = np.cos(p)*x-np.sin(p)*z
    b = np.cos(p)*z+np.sin(p)*x
    return np.column_stack([a,np.cos(r)*y-np.sin(r)*b,np.sin(r)*y+np.cos(r)*b])


def virtual_work(lock,report):
    """Independent finite difference gradient of gravitational, elastic and
    contact work at the saved equilibrium. No solver Jacobians or Hessians."""
    q = np.array(report['q_rad'])
    s = np.r_[0.,lock.ds.cumsum()]
    s /= s[-1]
    mids = .5*(s[1:]+s[:-1])
    areas = np.zeros(len(s))
    # Material mass is proportional to mean area * unstrained vertical step.
    for i in range(len(s)-2,-1,-1):
        areas[i] = 2.*lock.mass[i]/(-lock.d[i,2])-areas[i+1]
    rigidity = .15+.85*(.5*(areas[:-1]+areas[1:])/areas.mean())**1.8
    k = (rigidity/lock.ds)[:,None]*[.0009,.0085]
    markers = []
    for row in report['solution']['active']:
        ids = lock.hair_map[lock.F[row['hair_face']]]
        force = row['reaction_over_Mg']*np.array(row['normal'])
        markers.append((ids,force,np.array(row['barycentric'])))
    def phi(q):
        c = np.cumsum(np.vstack([lock.rest[0],rotate(lock.d,angles(mids,q))]),axis=0)
        theta = angles(s,q)
        displacement = c[:,2]-lock.rest[:,2]
        potential = lock.mass@(.5*(displacement[1:]+displacement[:-1]))
        elastic = .5*(k*np.diff(theta,axis=0)**2).sum()
        work = 0.
        for ids,force,w in markers:
            t = lock.t[ids]
            i = lock.i[ids]
            off = lock.offset[ids]
            p0 = c[i]+rotate(off,theta[i])
            p1 = c[i+1]+rotate(off,theta[i+1])
            points = (1.-t)*p0+t*p1+lock.fixed_offset[ids]
            work += force@(w@points)
        return np.array([potential,elastic,work])
    def gradients(h):
        result = []
        for j in range(q.size):
            d = np.zeros_like(q)
            d.ravel()[j] = h
            result.append((phi(q+d)-phi(q-d))/(2.*h))
        return np.stack(result)
    J = gradients(1.e-6)
    K = gradients(5.e-7)
    raw = J[:,0]+J[:,1]
    res = np.linalg.norm(raw-J[:,2])/np.linalg.norm(raw)
    return dict(residual=float(res),step_halving_delta_BU=float(np.max(abs(J-K))),
                energy_per_Mg_BU=float(phi(q)[:2].sum()),
                gradient_saved=float(report['solution']['residual']),
                energy_saved=float(report['solution']['energy_per_Mg_BU']))


def inspect_fit(fitted=hc.FIT,source=SURFACES,out=hc.STUDY/'verification.json'):
    fit = json.loads(Path(fitted).read_text())
    assert fit['source_support_sha256']==hc._digest(source)
    assert fit['source_head_sha256']==hc._digest(HEAD)
    surfaces = read_surfaces(source)
    targets = {name:hc._geom().Mesh(v,f) for name,(v,f) in surfaces.items()}
    pivot = (.043,0.,.96)
    report = dict(solution_sha256=hc._digest(fitted),guides=hc.guides_check(fitted=fitted),
                  pivot_BU=pivot,
                  note='Rigid perturbations of cheek locks only, other surfaces fixed. Counts refer to triangle contacts. No dynamics or head range-of-motion claim.')
    for side,_ in hc.SIDES:
        result = {}
        lock = Lock(side)
        solved = fit[side]
        C,R = np.array(solved['guide_BU']),np.array(solved['frames'])
        X = lock.surface(np.array(solved['q_rad']).ravel(),cast=True)
        def compare(x):
            bvh = hc._geom().Mesh(x,lock.F)
            return {k:dict(**bvh.check(t),**bvh.xgap(t)) for k,t in targets.items()}
        result['A03_shape'] = compare(lock.fixed)
        result['balanced_80'] = compare(X)
        result['virtual_work'] = virtual_work(lock,solved)
        for num,idx in ((8,range(0,81,10)),(21,hc.NODES21)):
            ct,rt = hc._frames21(C,R,lock.ds,idx)
            sample = hc._replay(ct,rt,lock.i,lock.t,lock.offset)
            co = lock.co.copy()
            co[lock.move] = co[lock.move].astype(float)+(sample-lock.current)@np.linalg.inv(lock.transform[:3,:3]).T
            approx = co@lock.transform[:3,:3].T+lock.transform[:3,3]
            result['interpolated_'+str(num)] = compare(approx)
        probe = []
        for axis in 'xyz':
            for angle in (-.5,-.25,.25,.5):
                lock.bvh.pose(hc._geom().rot(axis,angle,pivot))
                paircounts = {k:lock.bvh.check(t,overlap_only=True)['contacts'] for k,t in targets.items()}
                probe.append(dict(axis=axis,deg=angle,contacts=paircounts))
        result['rigid_probes'] = probe
        report[side] = result
    report['rigid_probes_with_contacts'] = sum(any(any(report[side]['rigid_probes'][i]['contacts'].values())
                                                         for side,_ in hc.SIDES) for i in range(len(probe)))
    report['rigid_probes_total'] = len(probe)
    hc._save(out,report)
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--baseline',action='store_true')
    parser.add_argument('--surfaces',type=Path,default=SURFACES)
    parser.add_argument('--fitted',type=Path,default=hc.FIT)
    parser.add_argument('--out',type=Path,default=hc.STUDY/'verification.json')
    args=parser.parse_args()
    if args.baseline:
        print(baseline()['A03_clothing_without_shawl'])
    else:
        report=inspect_fit(args.fitted,args.surfaces,args.out)
        for side,_ in hc.SIDES:
            print(side,report[side]['virtual_work'])
            for key in ('A03_shape','balanced_80','interpolated_21','interpolated_8'):
                print(key,{name:(r['contacts'],r['distance_BU']) for name,r in report[side][key].items()})
        print('Rigid perturbations with additional contact',report['rigid_probes_with_contacts'],'/',report['rigid_probes_total'])
