"""Static local marker, support and hidden proxy audit. No Blender or full meshes."""
from pathlib import Path
from hashlib import sha256
import json
import sys
sys.dont_write_bytecode = True
import numpy as np
from proxies import loft, intersections


HERE = Path(__file__).resolve().parent
P = HERE.parents[1]
B = P.parent
R2 = B/'E02-F01/continuation'
FLOOR, TOLERANCE, MARGIN = .018, .00001, .00010


def read(path):
    return json.loads(path.read_text())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


class Surface:
    def __init__(self, v, f):
        self.v, self.f = v.astype(float), f
        self.t = self.v[f]
        self.lo, self.hi = self.t.min(1).T.copy(), self.t.max(1).T.copy()
        edges, count = np.unique(np.sort(np.c_[f.ravel(), np.roll(f,1,axis=1).ravel()],axis=1),
                                 axis=0, return_counts=True)
        self.edges = self.v[edges]
        self.border_min = float(self.edges[count==1,:,2].min())
        assert (count==1).sum()==96 and count.max()==2

    def section(self, axis, level):
        a,b = self.edges.transpose(1,0,2)
        k = (a[:,axis] <= level) != (b[:,axis] <= level)
        u = a[k]
        d = b[k]-u
        return u + d*((level-u[:,axis])/d[:,axis])[:,None]

    def ray(self, point, axis):
        # Directed line through a point. Count distinct triangle crossings only.
        i,j = (axis+1)%3, (axis+2)%3
        mask = ((self.lo[i]<=point[i]) & (point[i]<=self.hi[i]) &
                (self.lo[j]<=point[j]) & (point[j]<=self.hi[j]))
        a,b,c = self.t[mask].transpose(1,0,2)
        u,v,w = b-a, c-a, point-a
        det = u[:,i]*v[:,j]-u[:,j]*v[:,i]
        with np.errstate(divide='ignore',invalid='ignore'):
            s = (w[:,i]*v[:,j]-w[:,j]*v[:,i])/det
            t = (u[:,i]*w[:,j]-u[:,j]*w[:,i])/det
            ok = (abs(det)>1e-18)&(s>=-1e-9)&(t>=-1e-9)&(s+t<=1+1e-9)
        z = np.sort(a[ok,axis]+s[ok]*u[ok,axis]+t[ok]*v[ok,axis])
        return z[np.r_[True, np.diff(z)>1e-10]] if len(z) else z

    def inside(self, pt):
        # The only open cut is above every marker and every proxy vertex.
        assert pt[2] < self.border_min
        counts = [int((self.ray(pt,k)<pt[k]).sum()) % 2 for k in (0,1,2)]
        assert len(set(counts)) == 1, (pt,counts)
        return bool(counts[0])

    def distance(self, pt):
        # A nearest vertex bounds the distance to the nearest triangle from above.
        radius = np.linalg.norm(self.v-pt,axis=1).min()+1e-11
        keep = np.ones(len(self.t),bool)
        for k in range(3):
            keep &= (self.lo[k]<=pt[k]+radius)&(self.hi[k]>=pt[k]-radius)
        a = self.t[keep]-pt
        edge = np.roll(a,-1,axis=1)-a
        normal = np.cross(edge[:,0],edge[:,1])
        normal /= np.linalg.norm(normal,axis=1)[:,None]
        dot = lambda x,y: (x*y).sum(axis=-1)
        inside = np.all(dot(np.cross(edge,-a),normal[:,None,:])>=0,axis=1)
        plane = abs(dot(normal[inside],a[inside,0])).min(initial=np.inf)
        t = np.clip(-dot(edge,a)/dot(edge,edge),0,1)
        boundary = np.linalg.norm(a+t[:,:,None]*edge,axis=2).min()
        return float(min(plane,boundary))


def dimensions(mesh, ankle):
    cut = mesh.section(2,ankle[2])
    foot = np.vstack([mesh.v[mesh.v[:,2]<=ankle[2]],cut])
    spans = np.ptp(foot,axis=0)
    center = (cut.max(0)+cut.min(0))/2
    narrow = min((float(np.ptp(mesh.section(2,z)[:,1])), float(z))
                 for z in FLOOR+np.arange(50,106)*.001)
    return dict(length_X_BU=float(spans[0]), width_Y_BU=float(spans[1]),
                bounds_BU=[foot.min(0).tolist(),foot.max(0).tolist()],
                ankle_section_xyz_center_BU=center.tolist(), ankle_section_depth_width_BU=np.ptp(cut,0)[:2].tolist(),
                center_minus_marker_BU=(center-ankle).tolist(), narrow_width_BU=narrow[0], narrow_world_Z_BU=narrow[1])


def contact(mesh, side, old_support, parents):
    v = mesh.v
    x,y,z = v.T
    dy = y-.0667 if side=='L' else -y-.0674
    patch = (x>=.055)&(x<.075)
    zones = dict(heel=x<.026,arch=(x>=.026)&(x<.055),forefoot=(x>=.055)&(x<.081),tips=x>=.081,
                 medial_ball=patch & (dy<-.004), lateral_ball=patch & (dy>.006))
    near = z <= FLOOR+TOLERANCE+1e-9
    assert abs(z.min()-FLOOR)<1e-8
    out = {}
    for k, keep in zones.items():
        pts = v[near & keep]
        result = dict(count=len(pts), min_z_BU=float(z[keep].min()))
        prior = old_support['regions'][k]
        assert result['count']==prior['within_1e-5_BU'] and abs(result['min_z_BU']-prior['minimum_z_BU'])<1e-10
        if len(pts):
            center = pts.mean(0)
            assert np.allclose(center,prior['contact_center_BU'],rtol=0,atol=1e-10)
            floor = mesh.ray(center,2)[0]
            result.update(centroid_BU=center.tolist(), surface_at_centroid_BU=[*center[:2],floor],
                          surface_minus_centroid_Z_BU=float(floor-center[2]))
        out[k] = result
    counts = []
    for i in range(5):
        idx = np.unique(mesh.f[(parents>=648+92*i)&(parents<740+92*i)])
        counts.append(int((near[idx]&zones['tips'][idx]).sum()))
    assert sum(counts)==out['tips']['count']
    arch = {at: float(mesh.section(0,float(at))[:,2].min()-FLOOR)
            for at in old_support['lowest_arch_clearance_by_x_BU']}
    assert all(abs(arch[x]-d)<1e-9 for x,d in old_support['lowest_arch_clearance_by_x_BU'].items())
    return dict(total=int(near.sum()), regions=out, tips_by_digit=counts, arch_at_X_BU=arch,
                matches_R2_footwear_QA=True)


def markers(mesh, side, registry):
    joints = registry['joints']
    detail = {}
    for key,marker in joints.items():
        if not key.endswith('.'+side) or marker['xyz'][2]>=mesh.border_min:
            continue
        pt = np.array(marker['xyz'])
        measured = mesh.distance(pt)
        d = dict(xyz_BU=pt.tolist(), nearest_surface_distance_BU=measured)
        if key.split('.')[0] in ['heel','ball']:
            surface = mesh.ray(pt,2)[0]
            d.update(surface_minus_point_Z_BU=float(surface-pt[2]),
                     contact=bool(abs(surface-pt[2])<=TOLERANCE and abs(surface-FLOOR)<=TOLERANCE))
        else:
            d['inside'] = mesh.inside(pt)
            if '.tip.' in key:
                d['tip_front_clearance_BU'] = float(mesh.ray(pt,0).max()-pt[0])
        parent = joints[marker['parent']]['xyz']
        assert abs(np.linalg.norm(pt-parent)-marker['edge_BU'])<1e-9
        detail[key] = d
    assert len(detail)==15
    return detail


def proxies(mesh, side, registry, revised):
    detail = {}
    for kind in ('foot','shin'):
        key = kind+'.'+side
        record = next(p for p in registry['proxies'] if p['key']==key)
        if revised:
            source = 'proposal.json' if kind=='shin' else 'foot_proposal.json'
            assert record['sections']==read(HERE/source)[key]['sections']
        v,f = loft(record)
        assert v[:,2].max() < mesh.border_min
        outside = [i for i,pt in enumerate(v) if not mesh.inside(pt)]
        pairs = intersections(mesh.t, v[f])
        item = dict(vertices=len(v),triangles=len(f),outside_count=len(outside),outside_vertex_ids=outside,
                    max_outside_distance_BU=max((mesh.distance(v[i]) for i in outside),default=0.),
                    intersecting_triangle_pairs=pairs)
        if revised:
            assert not outside and not pairs and intersections(mesh.t,v[f],MARGIN)==0
            item['conservative_clearance_BU'] = MARGIN
        detail[key] = item
    return detail


def audit():
    old, new = read(B/'E02/records/joints.json'), read(P/'records/joints.json')
    proof = read(R2/'qa/reopened.json')
    foot_audit = read(R2/'team/06/reopen-feet.json')
    contact_audit = read(R2/'team/08/reopened.json')
    assert proof['pass_all'] and foot_audit['ok'] and contact_audit['passed']
    assert proof['hashes']['xyz']==new['calibration']['surface_sha256']
    assert old['support']['ground_Z']==new['support']['ground_Z']==FLOOR
    changed = sorted(k for k,d in new['joints'].items() if d['xyz']!=old['joints'][k]['xyz'])
    assert set(changed)=={name+'.'+s for name in ('heel','ball','toe1.tip') for s in 'LR'}
    assert all(d['axes_xyz']==old['joints'][k]['axes_xyz'] for k,d in new['joints'].items())
    report = dict(units='world BU',ground_Z=FLOOR,tolerance_BU=TOLERANCE,edited_markers=changed,
                  axes_unchanged=True, R2_model_record_sha256=proof['sha256'],
                  ankle_spacing_BU=float(np.linalg.norm(np.subtract(*[new['joints']['ankle.'+s]['xyz'] for s in 'LR']))),
                  sides={})
    for side in 'LR':
        path = R2/f'work/reopen{side}.npz'
        expanded = P/f'work/calf{side}.npz'
        assert digest(path)==foot_audit[side]['input_sha256']
        with np.load(path) as d, np.load(expanded) as c, np.load(B/f'E02-F01/work/{side}.npz') as a:
            small = Surface(d['v'],d['f'])
            large = Surface(c['v'],c['f'])
            baseline = Surface(a['v'],a['f'])
            mapping = np.searchsorted(c['ids'],d['ids'])
            assert np.array_equal(c['ids'][mapping],d['ids']) and np.array_equal(c['v'][mapping],d['v'])
            assert np.array_equal(a['ids'],d['ids'])
            parents = d['parent']
        ankle = new['joints']['ankle.'+side]['xyz']
        data = dict(foot_sha256=digest(path),calf_sha256=digest(expanded),
                    calf_vertices=len(large.v),calf_triangles=len(large.f),lowest_boundary_Z_BU=large.border_min,
                    matched_R2_vertices=len(small.v), E02=dimensions(baseline,ankle), R2=dimensions(small,ankle),
                    support=contact(small,side,contact_audit['geometry'][side]['support'],parents),
                    previous_markers_on_R2=markers(large,side,old), integrated_markers=markers(large,side,new),
                    previous_proxies_on_R2=proxies(large,side,old,False), integrated_proxies=proxies(large,side,new,True))
        assert all(m.get('inside',m.get('contact')) for m in data['integrated_markers'].values())
        for key,zone in [('heel','heel'),('ball','medial_ball')]:
            expected = data['support']['regions'][zone]['surface_at_centroid_BU']
            assert np.allclose(data['integrated_markers'][key+'.'+side]['xyz_BU'],expected,atol=1e-10,rtol=0)
        report['sides'][side] = data
        print(side,'support',data['support']['total'],'markers',len(data['integrated_markers']),
              'old and new proxy pairs',[[p['intersecting_triangle_pairs'] for p in data[k].values()]
              for k in ['previous_proxies_on_R2','integrated_proxies']])
    report['ok'] = True
    return report


if __name__=='__main__':
    if not __debug__:
        raise RuntimeError('Use python3 -B without -O')
    (HERE/'support.json').write_text(json.dumps(audit(),indent=1,ensure_ascii=False,allow_nan=False)+'\n')
