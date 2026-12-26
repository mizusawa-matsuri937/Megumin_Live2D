"""Finalize the trial with the triangle splits inherited on both feet.

The original two sides use different diagonals. Use each readback triangle
pair in the same local coordinate system for a short, bounded adjustment.
"""
from scipy.optimize import minimize
from web import HERE, load, local, np, cKDTree
from audit import dot, unit


def adjacent(f, n):
    i,j = f.ravel(), np.roll(f,-1,axis=1).ravel()
    key = np.minimum(i,j).astype('i8')*n + np.maximum(i,j)
    order = np.argsort(key)
    _,first,counts = np.unique(key[order],return_index=True,return_counts=True)
    a = first[counts==2]
    return np.column_stack((order[a]//3,order[a+1]//3))


def smooth(p, ff, editable):
    constraints = []
    # Preserve already gentle slopes. Include all nearly sharp edges on each
    # side, even where the edge itself has no editable vertices.
    for f in ff:
        i,j = adjacent(f,len(p)).T
        a,b,c = p[f].transpose(1,0,2)
        n = unit(np.cross(b-a,c-a))
        active = editable[f].any(1)
        apply = (dot(n[i],n[j]) < np.cos(np.deg2rad(26))) & (active[i] | active[j])
        constraints.append(f[np.column_stack([i[apply],j[apply]])])
    pairs = np.concatenate(constraints)
    vertices,inv = np.unique(pairs,return_inverse=True)
    local_f = inv.reshape(-1,3)
    m = len(vertices)
    aligned = p[vertices]
    active = editable[vertices]
    aa,bb,cc = local_f.T
    target = np.cos(np.deg2rad(29.5))
    def score(x):
        change = np.zeros_like(aligned)
        change[active] = x.reshape(-1,3)
        points = aligned+change
        ab,ac = points[bb]-points[aa],points[cc]-points[aa]
        cross = np.cross(ab,ac)
        area = np.linalg.norm(cross,axis=1)[:,None]
        nn = cross/area
        excess = np.maximum(target-dot(nn[::2],nn[1::2]),0)
        dn = -np.repeat(excess,2)[:,None]*nn[np.arange(len(nn))^1]
        ds = (dn-dot(nn,dn)[:,None]*nn)/area
        de,df = np.cross(ac,ds),np.cross(ds,ab)
        grad = np.zeros((m,3))
        np.add.at(grad,aa,-de-df)
        np.add.at(grad,bb,de)
        np.add.at(grad,cc,df)
        drag = 2.5
        return .5*(excess@excess+drag*(x@x)),grad[active].ravel()+drag*x
    start = np.zeros(3*int(active.sum()))
    result = minimize(score,start,method='L-BFGS-B',jac=True,bounds=[(-.003,.003)]*len(start),
                      options={'maxiter':130,'gtol':1e-8,'ftol':1e-13})
    assert result.success
    corr = np.zeros_like(p)
    corr[vertices[active]] = result.x.reshape(-1,3)
    print('inherited hinge pairs',len(pairs),'active vertices',active.sum(),
          'penalty',score(start)[0],result.fun)
    return corr


def finish(base):
    L,R = [load('work/reopen',s) for s in 'LR']
    v,r = [local(g['v'],s)*1000 for g,s in zip((L,R),'LR')]
    _,ix = cKDTree(v).query(r)
    assert np.unique(ix).size == len(v)
    shift = base['L'].copy()
    x,y,z = v.T
    freeze = (y< -9.5)&(z<1.92)&(x>78.)
    shift[freeze] = 0.
    p = v+1000.*shift
    active = (shift!=0).any(1) & (z>2.75) & (z<11.5) & (x>78.5) & (x<85.28)
    active &= ((y< -6.) & (y> -12.)) | ((y>6.) & (y<10.6))
    refine = smooth(p,[L['f'],ix[R['f']]],active)
    out = {}
    for g,s,link,factor in [(L,'L',np.arange(len(ix)),1.),(R,'R',ix,-1.)]:
        trial = base[s].copy()
        trial[freeze[link]] = 0.
        real = g['v']+trial
        edit = refine[link]*[.001,.001*factor,.001]
        target = (real.astype(float)+edit).astype('f')
        out[s] = target - g['v']
        assert np.array_equal(target,g['v']+out[s])
        change = out[s]-base[s]
        print(s,'points',np.any(change!=0,axis=1).sum(),'max BU',np.linalg.norm(change,axis=1).max())
    return out


if __name__ == '__main__':
    src = np.load(HERE/'refine.npz')
    np.savez_compressed(HERE/'finish.npz',**finish(src))
