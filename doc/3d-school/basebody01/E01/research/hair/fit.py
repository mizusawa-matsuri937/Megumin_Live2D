"""Re-equilibrate A03 cheek locks on the actual E01 support triangles.

Only consumes local NPZ extracts and previous *unloaded* A02 rod data. Every
constraint acts on material points and actual triangles, not just the guide.
"""
from pathlib import Path
import sys
import json
import argparse
import time
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[2] / 'src'))
import hair_check as hc

HEAD = hc.ROOT/'work/head_hair.npz'
SURFACES = hc.ROOT/'work/support_K.npz'
CONTACT = .00030


def basis(s,n):
    """Cardinal Hermite basis with clamped derivatives and fixed root angles."""
    x = np.minimum(s,1)*n
    i = np.clip(np.floor(x).astype(int),0,n-1)
    t = (x-i)[:,None]
    b = np.eye(n+1)[:,1:]
    m = np.zeros_like(b)
    m[1:-1] = (b[2:]-b[:-2])*.5
    return b[i]+(3.-2.*t)*t**2*(b[i+1]-b[i])+t*(1.-t)*((1.-t)*m[i]-t*m[i+1])


class Lock:
    def __init__(self,side,head=HEAD):
        self.side = side
        sign = dict(hc.SIDES)[side]
        g = hc._data()
        self.rest = g[side+'_rest']
        self.ds = g[side+'_segment_BU']
        self.mass = g[side+'_mass']
        self.load = np.cumsum(self.mass[::-1])[::-1]-.5*self.mass
        self.d = np.diff(self.rest,axis=0)
        s = np.r_[0.,self.ds.cumsum()]
        s /= s[-1]
        a03 = json.loads((hc.LOCKS/'equilibrium.json').read_text())[side]
        self.q0 = np.array(a03['q_rad']).ravel()
        self.N = n = self.q0.size//2
        self.B = basis(s,n)
        self.M = basis((s[:-1]+s[1:])*.5,n)
        # Invert m[i] ∝ (area[i]+area[i+1]) / 2 * (-ΔZ[i]), with zero tip.
        means = self.mass/(-self.d[:,2])
        area = np.zeros(len(s))
        for k in range(len(s)-2,-1,-1):
            area[k] = 2.*means[k]-area[k+1]
        assert (area>=0).all()
        stiffness = .15+.85*(means/area.mean())**1.8
        grad = np.diff(self.B,axis=0)
        self.K = np.kron(grad.T@((stiffness/self.ds)[:,None]*grad),np.diag(a03['EI_over_Mg_BU2']))
        self.source = dict(section_area_ratio_means=(means/area.mean()).tolist(),
                           EI_over_Mg_BU2=a03['EI_over_Mg_BU2'])
        state = self.state(self.q0)
        np.testing.assert_allclose(state[0],g[side+'_guide'],atol=3e-15,rtol=0.)
        np.testing.assert_allclose(state[1],g[side+'_frames'],atol=3e-15,rtol=0.)
        energy,_,_ = self.energy(self.q0)
        assert abs(energy-(a03['potential_per_weight_BU']+a03['bend_energy_per_weight_BU']))<1e-13
        take = g['labels']==sign
        self.ids = g['ids'][take]
        self.i = g['interval'][take].astype(np.int32)
        self.t = g['fraction'][take,None].astype(float)
        self.offset = g['offset_BU'][take].astype(float)
        self.current = hc._replay(*state,self.i,self.t,self.offset)
        self.transform = np.array(json.loads((hc.A03/'records/assembly.json').read_text())['head_local_to_world'])
        if head:
            with np.load(head) as part:
                f,co = part['f'],part['co']
            idx = np.unique(f)
            keep = sign*co[:,1]>0.
            idx = idx[keep]
            self.co = co[keep].copy()
            face_mask = np.zeros(int(f.max()+1),bool)
            face_mask[idx]=True
            self.F = np.searchsorted(idx,f[face_mask[f[:,0]]]).astype(np.int32)
            assert self.F.max() < len(idx)
            assert face_mask[f[face_mask[f[:,0]]]].all()
            self.move = np.searchsorted(idx,self.ids)
            assert np.array_equal(idx[self.move],self.ids)
            self.fixed = self.co@self.transform[:3,:3].T + self.transform[:3,3]
            self.hair_map = np.full(len(idx),-1,int)
            self.hair_map[self.move] = np.arange(len(self.move))
            self.fixed_offset = self.fixed[self.move]-self.current
            assert np.linalg.norm(self.fixed_offset,axis=1).max()<5e-8
            self.bvh = hc._geom().Mesh(self.fixed,self.F)
            self.contacts = {}

    def state(self,q):
        mid = hc._R(self.M@q.reshape(-1,2))
        seg = np.einsum('nij,nj->ni',mid,self.d)
        return np.cumsum(np.vstack([self.rest[0],seg]),axis=0),hc._R(self.B@q.reshape(-1,2))

    def energy(self,q):
        """Potential per unit weight and exact gravity Hessian in BU."""
        x,y,z = self.d.T
        p,r = (self.M@q.reshape(-1,2)).T
        a,b,u,v = np.cos(p),np.sin(p),np.cos(r),np.sin(r)
        tilt = x*b+z*a
        fx = x*a-z*b
        fz = tilt*u+y*v
        U = self.load@(fz-z)+.5*(q@self.K@q)
        dU = np.column_stack([u*fx,y*u-v*tilt])
        d2U = np.array([[-u*tilt,-v*fx],[-v*fx,-fz]]).transpose(2,0,1)
        H = np.einsum('i,ij,ikl,im->jkml',self.load,self.M,d2U,self.M,optimize=True)
        return U, (self.M.T@(self.load[:,None]*dU)).ravel()+self.K@q, H.reshape(q.size,q.size)+self.K

    def surface(self,q,cast=False):
        new = hc._replay(*self.state(q),self.i,self.t,self.offset)
        if cast:
            local = self.co.copy()
            local[self.move] = self.co[self.move].astype(float)+(new-self.current)@np.linalg.inv(self.transform[:3,:3]).T
            X = local@self.transform[:3,:3].T+self.transform[:3,3]
        else:
            X = self.fixed.copy()
            X[self.move] = new+self.fixed_offset
        self.bvh.v = np.ascontiguousarray(X)
        self.bvh.pose(np.eye(4))
        return X

    def jacobian(self,q,rows):
        if not rows: return np.empty((0,len(q)))
        ids = self.hair_map[self.F[[r['hair_face'] for r in rows]]].ravel()
        if np.any(ids<0): raise ValueError('Fixed roots touching support surface')
        ij,tj,rj = self.i[ids],self.t[ids],self.offset[ids]
        n = np.array([r['normal'] for r in rows])
        w = np.array([r['w'] for r in rows])
        def projected(q):
            v = hc._replay(*self.state(q),ij,tj,rj)
            return np.einsum('ij,ijk,ik->i',w,v.reshape(-1,3,3),n)
        return np.column_stack([(projected(q+e)-projected(q-e))/2.e-6 for e in 1.e-6*np.eye(len(q))])

    def _point(self,X,p):
        """Recover a triangle at a projected witness, for infeasible starts."""
        p = np.asarray(p)
        r = self.F
        near = (np.abs(X-p)<.003).all(1)
        ids = np.flatnonzero(near[r].any(1))
        tr = X[r[ids]]
        j = ((tr.max(1)>=p-1.e-9)&(tr.min(1)<=p+1.e-9)).all(1)
        for i in ids[j]:
            tri = X[r[i]]
            w = barycentric(tri,p)
            if w.min()>-1.e-7 and np.linalg.norm(w@tri-p)<1.e-9:
                return i,w
        raise ValueError('Unable to attach projected constraint to surface')

    def constraints(self,X,patches,check_depth=False):
        rows = []
        for key,layer in patches.items():
            rec = self.bvh.check(layer)
            distance = rec['distance_BU']
            if distance>.016 and not check_depth: continue
            if rec['contacts'] or check_depth:
                depth,gaps = self.bvh.xgap(layer,per_face=True)
                if depth.get('x_gap_BU',1.)<=1.e-8:
                    p = np.array(depth['front_surface'])
                    j = int(np.argmin(gaps))
                    tri = layer.v[layer.faces[j]]
                    n = np.cross(tri[1]-tri[0],tri[2]-tri[0])
                    n *= np.sign(n[0])/np.linalg.norm(n)
                    k,w = self._point(X,p)
                    d = n[0]*depth['x_gap_BU']
                    rows.append(dict(layer=key,hair_face=k,normal=n,w=w,point=p,distance=d))
                    continue
            if distance>.016: continue
            if distance<1.e-10: raise ValueError(('Unresolved contact',key,rec))
            p = np.array(rec['point_a'])
            n = (p-rec['point_b'])/distance
            k = rec['face_ids'][0]
            w = barycentric(X[self.F[k]],p)
            rows.append(dict(layer=key,hair_face=k,normal=n,w=w,point=p,distance=distance))
            if distance<.00050:
                # A whole height band can alternate between neighboring active
                # contact points. Re-query nearby triangle pairs independently.
                j = rec['face_ids'][1]
                self.contacts[key,k,j] = True
        unit = np.array([[0,1,2]],np.int32)
        keep = {}
        for key,k,j in self.contacts:
            layer = patches[key]
            if any(row['layer']==key and row['hair_face']==k for row in rows):
                keep[key,k,j] = True
                continue
            a,b = X[self.F[k]],layer.v[layer.faces[j]]
            if np.max(np.maximum(a.min(0)-b.max(0),b.min(0)-a.max(0)))>.00050: continue
            rec = hc._geom().Mesh(a,unit).check(hc._geom().Mesh(b,unit))
            d = rec['distance_BU']
            if 1.e-9<d<.00050:
                p = np.array(rec['point_a'])
                n = (p-rec['point_b'])/d
                rows.append(dict(layer=key,hair_face=k,normal=n,w=barycentric(a,p),point=p,distance=d))
                keep[key,k,j] = True
        self.contacts = keep
        return rows


def barycentric(tri,p):
    uv = np.linalg.lstsq((tri[:2]-tri[2]).T,p-tri[2],rcond=None)[0]
    return np.r_[uv,1.-uv.sum()]


def qp(H,g,G,h):
    """Small active-set quadratic program, lower-bound constraints."""
    free = -np.linalg.solve(H,g)
    forces = np.zeros(len(G))
    if not len(G): return free,forces
    T = np.linalg.solve(H,G.T)
    A,b = G@T,h-G@free
    active = []
    for _ in range(96):
        residual = b-A@forces
        j = int(np.argmax(residual))
        if residual[j]<1e-11 or j in active: break
        active.append(j)
        while active:
            x = np.linalg.solve(A[np.ix_(active,active)]+1.e-13*np.eye(len(active)),b[active])
            if x.min()>=0:
                forces.fill(0.)
                forces[active]=x
                break
            n = int(np.argmin(x))
            forces[active[n]] = 0.
            active.pop(n)
    return free+T@forces,forces


def support(surfaces,sign):
    patches = {}
    for name,(v,f) in surfaces.items():
        # Keep wide bounds; the independent check uses the untrimmed surfaces.
        v = v.astype(float)
        f = f[(v[:,2]>.785)[f].any(1)&(v[:,0]>.001)[f].any(1)
              &(v[:,1]*sign>-.005)[f].any(1)&(v[:,1]*sign<.105)[f].any(1)]
        if not len(f): continue
        zone = np.floor(v[f,2].mean(1)/.004).astype(int)
        for z in np.unique(zone):
            xyz,faces = hc._compact(v,f[zone==z])
            m = hc._geom().Mesh(xyz,faces)
            m.faces = faces
            patches[name+'@'+str(z)] = m
    return patches


def detail(r,force):
    return dict(layer=r['layer'], hair_face=int(r['hair_face']),barycentric=r['w'].tolist(),
                distance_BU=float(r['distance']), point_BU=r['point'].tolist(),normal=r['normal'].tolist(),
                reaction_over_Mg=float(force))


def solve(side,surfaces,num=45):
    start=time.monotonic()
    lock = Lock(side)
    q = lock.q0.copy()
    history = []
    patches = support(surfaces,dict(hc.SIDES)[side])
    if not patches: raise ValueError('No support triangles')
    best = None
    for k in range(num):
        X = lock.surface(q)
        constraints = lock.constraints(X,patches,check_depth=k==0)
        J = lock.jacobian(q,constraints)
        h = np.array([CONTACT-r['distance'] for r in constraints])
        U,g,H = lock.energy(q)
        dq,forces = qp(H,g,J,h)
        residual = float(np.linalg.norm(g-J.T@forces)/np.linalg.norm(g))
        max_dq = float(np.max(abs(dq)))
        max_h = float(max(h,default=-.016))
        contact_set = [detail(r,force) for r,force in zip(constraints,forces) if force>1.e-8]
        vertical = sum(item['normal'][2]*item['reaction_over_Mg'] for item in contact_set)
        rec = dict(step=k,energy_per_Mg_BU=float(U),residual=residual,step_rad=max_dq,
                   clearance_BU=CONTACT-max_h,vertical_support_fraction=vertical,active=contact_set)
        history.append(rec)
        print(side,k,'U %.8f | r %.6g | step %.7g | gap %.8f | support %.5f | %.2f s'%
              (U,residual,max_dq,CONTACT-max_h,vertical,time.monotonic()-start),flush=True)
        score = residual+1.e5*abs(max_h)
        if best is None or score<best[0]: best = (score,q.copy(),rec)
        if max_dq<5.e-7 and residual<1.e-5 and abs(max_h)<1.e-8: break
        if k==num-1: break
        factor = .8 if k<7 else .5 if k<18 else .28 if k<29 else .12
        q = q+min(factor,.12/(max_dq+1.e-12))*dq
    _,q,selected = best
    X = lock.surface(q,cast=True)
    c,R = lock.state(q)
    arr = np.linalg.norm(np.diff(c,axis=0),axis=1)
    shift = X-lock.fixed
    t = np.diff(c,axis=0)/arr[:,None]
    checks = {}
    for label,(v,f) in surfaces.items():
        tree = hc._geom().Mesh(v,f)
        checks[label] = dict(**lock.bvh.check(tree),**lock.bvh.xgap(tree))
    self_hits = lock.bvh.check(lock.bvh,ignore_shared=True,overlap_only=True)
    def normals(v):
        a,b,c = v[lock.F].transpose(1,0,2)
        n = np.cross(b-a,c-a)
        return n,np.linalg.norm(n,axis=1)
    n0,a0 = normals(lock.fixed)
    n1,a1 = normals(X)
    valid = (a0>0)&(a1>0)
    cosines = (n0[valid]*n1[valid]).sum(1)/(a0[valid]*a1[valid])
    summary = dict(guide_BU=c.tolist(),frames=R.tolist(),q_rad=q.reshape(-1,2).tolist(),length_BU=float(arr.sum()),
                 max_relative_strain=float(abs(arr/lock.ds-1.).max()),
                 max_turn_deg=float(np.rad2deg(np.arccos(np.clip((t[:-1]*t[1:]).sum(1),-1,1))).max()),
                 max_point_shift_BU=float(np.linalg.norm(shift,axis=1).max()),
                 low_tip_BU=X[np.argmin(X[:,2])].tolist(),
                 max_shift_from_A03_tip_BU=(c[-1]-hc._data()[side+'_guide'][-1]).tolist(),
                 compared_to_A03=dict(normal_cosine_min=float(cosines.min()),
                                      new_zero_area=int(np.sum((a0>0)&(a1==0))),
                                      area_ratio_range=[float(g(a1[valid]/a0[valid])) for g in (np.min,np.max)]),
                 support_checks=checks,self_hits=self_hits,solution=selected,iterations=history)
    summary['passed'] = bool(selected['residual']<1.e-3 and abs(selected['clearance_BU']-CONTACT)<1.e-7
                       and all(r['distance_BU']>=CONTACT-1.e-7 and r.get('x_gap_BU',1.)>0.
                               and r['contacts']==0 for r in checks.values())
                       and self_hits['contacts']==0 and cosines.min()>0 and not summary['compared_to_A03']['new_zero_area'])
    return summary


def read_surfaces(path):
    with np.load(path) as data:
        result = {k[:-2]:(data[k],data[k[:-2]+'_f']) for k in data if k.endswith('_v')}
    if 'neck' not in result and Path(path).name.startswith('support'):
        with np.load(hc.ROOT/'research/neck/socket_tangent.npz') as socket:
            result['neck'] = (socket['V'].astype(float),socket['F'])
    return result


def run(path=SURFACES,out=hc.FIT,num=45):
    surfaces = read_surfaces(path)
    report = dict(source_guides_sha256=hc._digest(hc.GUIDES),
                  source_head_sha256=hc._digest(HEAD),source_support_sha256=hc._digest(path),
                  targets={k:dict(vertices=len(v),triangles=len(f),xyz_world_sha256=hc._hash(v),
                                  triangles_sha256=hc._hash(f)) for k,(v,f) in surfaces.items()},
                  method='80 inextensible material sections per lock. 14 x 2 angular DOFs. '
                         'D02 unloaded rest and A03 school starting configuration. Free tips. '
                         'Frictionless nonlinear triangle distance constraints. World BU.',
                  clearance_BU=CONTACT,EI_over_Mg_BU2=[.0009,.0085])
    for side,_ in hc.SIDES:
        report[side] = solve(side,surfaces,num)
    hc._save(out,report)
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--surfaces',type=Path,default=SURFACES)
    parser.add_argument('--out',type=Path,default=hc.FIT)
    parser.add_argument('--steps',type=int,default=45)
    args=parser.parse_args()
    result = run(args.surfaces,args.out,args.steps)
    for side,_ in hc.SIDES:
        print(side,result[side]['passed'],result[side]['solution'])
    if not all(result[side]['passed'] for side,_ in hc.SIDES): raise SystemExit(1)
