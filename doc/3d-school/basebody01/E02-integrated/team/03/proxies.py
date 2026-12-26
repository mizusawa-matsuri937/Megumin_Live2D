"""Reconstruct the original E02 loft and measure it against a local R2 triangle mesh."""
from copy import deepcopy
import numpy as np


def adjusted(shin, side):
    # Same five heights, 12-sided rings and pole topology. Dimensions in BU.
    out = deepcopy(shin)
    for i, (x, y, a, b) in enumerate([
        (.0185, .0665, .0140, .0110),
        (.0162, .0663, .0130, .0092),
        (.0154, .0668, .0148, .0115),
        (.0155, .0673, .0210, .0170),
        (.0209, .0667, .0228, .0206),
    ], 1):
        out['sections'][i] = [x, y if side == 'L' else -y-.0007, out['sections'][i][2], a, b]
    return out


def proposal(old, side):
    out = deepcopy(old)
    if old['key'] == 'shin.' + side:
        out = adjusted(old, side)
    else:
        assert old['key'] == 'foot.' + side and np.isclose(out['sections'][7][0], .069)
        out['sections'][7][4] = .00555
    points, faces = loft(out)
    a,b,c = np.moveaxis(points[faces], 1, 0)
    out['signed_volume_BU3'] = float((a*np.cross(b,c)).sum()/6)
    out['min_area_BU2'] = float(np.linalg.norm(np.cross(b-a,c-a),axis=1).min()/2)
    assert out['signed_volume_BU3'] > 0 and out['min_area_BU2'] > 0
    return out


def loft(proxy):
    n = proxy['segments']
    q = np.arange(n) * 2*np.pi/n
    u = np.outer(np.cos(q), proxy['axis_u'])
    v = np.outer(np.sin(q), proxy['axis_v'])
    rings = np.asarray(proxy['sections'])
    vertices, faces = [rings[0,:3]], []
    for j, (x,y,z,a,b) in enumerate(rings[1:-1]):
        start = len(vertices)
        vertices.extend([x,y,z] + a*u + b*v)
        for i in range(n):
            k, l = start+i, start+(i+1)%n
            if j == 0:
                faces.append((0,l,k))
            else:
                faces.extend([(k-n,l-n,l), (k-n,l,k)])
    end = len(vertices)
    vertices.append(rings[-1,:3])
    faces.extend((end,start+i,start+(i+1)%n) for i in range(n))
    assert (len(vertices), len(faces)) == (proxy['vertices'], proxy['triangles'])
    return np.array(vertices), np.array(faces)


def intersections(tris, proxy, margin=0.0):
    """Count overlapping pairs. For a positive margin, count pairs not proven farther apart."""
    lower, upper = tris.min(1), tris.max(1)
    a, b = [], []
    for i, t in enumerate(proxy):
        hit = np.ones(len(lower),bool)
        for k in (2,0,1):
            hit &= (upper[:,k] >= t[:,k].min()-margin) & (lower[:,k] <= t[:,k].max()+margin)
        ids = np.flatnonzero(hit)
        a.extend(ids)
        b.extend([i]*len(ids))
    if not a:
        return 0
    ta, tb = tris[a], proxy[b]
    ea, eb = np.roll(ta,1,axis=1) - ta, np.roll(tb,1,axis=1) - tb
    na, nb = np.cross(ea[:,0], ea[:,1]), np.cross(eb[:,0], eb[:,1])
    axes = [na, nb]
    axes.extend(np.cross(ea[:,i],eb[:,j]) for i in range(3) for j in range(3))
    # In-plane axes also cover the coplanar case.
    axes.extend(np.cross(n,e[:,i]) for n,e in [(na,ea),(nb,eb)] for i in range(3))
    possible = np.ones(len(ta),bool)
    for ax in axes:
        pa = np.einsum('nij,nj->ni',ta,ax)
        pb = np.einsum('nij,nj->ni',tb,ax)
        eps = np.linalg.norm(ax,axis=1)*(1e-10+margin)
        possible &= (pa.min(1)<=pb.max(1)+eps)&(pb.min(1)<=pa.max(1)+eps)
    return int(possible.sum())


if __name__ == '__main__':
    import json
    from pathlib import Path
    base = Path(__file__).resolve().parents[3]
    joints = json.loads((base/'E02/records/joints.json').read_text())
    outputs = {'foot': {}, 'shin': {}}
    for side in 'LR':
        with np.load(base/f'E02-integrated/work/calf{side}.npz') as data:
            tri = data['v'].astype(float)[data['f']]
        for key in ['shin','foot']:
            p = next(x for x in joints['proxies'] if x['key']==key+'.'+side)
            new = proposal(p,side)
            outputs[key][p['key']] = new
            for shape in [p,new]:
                points, faces = loft(shape)
                pairs = intersections(tri,points[faces])
                print(key,side,len(faces),pairs)
                if shape is new:
                    assert pairs == 0
    for key, filename in [('shin','proposal.json'),('foot','foot_proposal.json')]:
        Path(__file__).with_name(filename).write_text(json.dumps(outputs[key],indent=2,
            ensure_ascii=False,allow_nan=False)+'\n')
