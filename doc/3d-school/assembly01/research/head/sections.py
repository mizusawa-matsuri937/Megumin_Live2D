"""Section measurements of a triangle export in D02 source world coordinates.
Reads only the data file passed on the command line. No Blender dependency.
"""
from pathlib import Path
import argparse
import csv
import json
import hashlib

import numpy as np


HOME = Path(__file__).resolve().parent


def planes(points, triangles, axis, levels):
    """Stream exact intersections of triangles with an axis-aligned plane.

    The half-open classification counts a triangle edge once at an exact hit.
    Each point is interpolated in float64. Return parent triangle indices.
    """
    p = points[:, axis][triangles]
    lo = p.min(axis=1)
    hi = p.max(axis=1)
    del p
    for level in levels:
        indices = np.flatnonzero((lo <= level) & (hi > level))
        corners = points[triangles[indices]].astype(np.float64)
        a = corners[:, :, axis] <= level
        # Vertex i is alone if it differs from *both* other vertices.
        odd = ((a != np.roll(a, 1, 1)) & (a != np.roll(a, -1, 1))).argmax(axis=1)
        row = np.arange(indices.size)
        ori = corners[row, odd]
        d = corners[row[:,None], (odd[:,None] + np.array([1,2])) % 3] - ori[:,None]
        frac = (level - ori[:,axis,None]) / d[:,:,axis]
        yield float(level), ori[:,None] + frac[:,:,None]*d, indices


def crossings(segments, axis, level):
    """3D hits with a second, perpendicular slice and the segment indices."""
    projected = segments[:,:,axis]
    side = projected <= level
    valid = np.flatnonzero(side[:,0] != side[:,1])
    s = segments[valid]
    delta = s[:,1] - s[:,0]
    t = (level - s[:,0,axis]) / delta[:,axis]
    return s[:,0] + delta*t[:,None], valid


def fmt(q):
    return '' if q is None else f'{q:.8f}'


def neck(points, triangles, y0, hair=None):
    has_hair = hair is not None
    out = []
    top = []
    for y, segs, ids in planes(points, triangles, 1, y0+np.arange(-14,15)*.005):
        probe = crossings(segs, 0, .015)[0][:,2]
        first = np.min(probe[probe > .31], initial=np.inf)
        for z in np.arange(62,101)*.005:
            if z >= first:
                # A ray that starts inside the head measures wall thickness, not free space.
                out.append([fmt(y-y0), fmt(z), '', '', '', '', '', 'above_first_contact'])
                continue
            pos, idx = crossings(segs, 2, z)
            x = pos[:,0]
            behind = np.flatnonzero(x <= .015)
            ahead = np.flatnonzero(x > .015)
            left = behind[x[behind].argmax()] if behind.size else None
            right = ahead[x[ahead].argmin()] if ahead.size else None
            pair = (left, right)
            labels = ['' if i is None or not has_hair else int(hair[ids[idx[i]]]) for i in pair]
            out.append([fmt(y-y0), fmt(z),
                        *(fmt(None if i is None else x[i]) for i in pair),
                        fmt(None if None in pair else x[right]-x[left]), *labels,
                        'open' if None in pair else 'bounded'])
        for x in np.arange(-19,25)*.005:
            pos, idx = crossings(segs, 0, x)
            z = pos[:,2]
            above = np.flatnonzero(z > .31)
            k = above[z[above].argmin()] if above.size else None
            flag = '' if k is None or not has_hair else int(hair[ids[idx[k]]])
            top.append([fmt(y-y0), fmt(x), fmt(None if k is None else z[k]), flag])
    for filename, fields, data in [('neck.csv', ['Y_offset', 'Z', 'behind_X', 'ahead_X', 'gap_X', 'behind_hair', 'ahead_hair', 'status'], out),
                                   ('ceiling.csv', ['Y_offset', 'X', 'first_Z', 'hair'], top)]:
        with (HOME/filename).open('w', newline='') as f:
            w = csv.writer(f)
            w.writerow(fields)
            w.writerows(data)
    return len(out), len(top)


def locks(points, triangles, y0, chin, H):
    out = []
    # Start below short hair. At and above .05 H, lateral bands may include that hair.
    for z, segs, ids in planes(points, triangles, 2, chin - np.arange(6,62)*.01*H):
        for sign, side in [(-1,'R'), (1,'L')]:
            endpoints = segs.reshape(-1,3)
            local = endpoints[sign*(endpoints[:,1] - y0) > 0]
            breadth = sign * (local[:,1] - y0)
            x = local[:,0]
            out.append([side, fmt((chin-z)/H), fmt(z),
                        fmt(breadth.min()/H), fmt(breadth.max()/H), fmt(x.min()/H),
                        fmt(x.max()/H), fmt(breadth[x.argmin()]/H)])
    with (HOME/'locks.csv').open('w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['side', 'below_chin_H', 'Z', 'inner_H', 'outer_H', 'rear_X_H', 'front_X_H', 'at_rear_lateral_H'])
        w.writerows(out)
    return len(out)


def run(v, f, full, ids, hair=None):
    assert v.ndim == 2 and f.ndim == 2 and v.shape[1] == 3 and f.shape[1] == 3
    assert f.min() >= 0 and f.max() < len(v) and np.isfinite(v).all()
    assert hair is None or hair.shape == (len(f),)
    assert len(full) == 2477769 and np.array_equal(full[ids], v)
    x,y,z = full.T
    y0 = .5 * (float(y.max()) + float(y.min()))
    j = np.flatnonzero((x > .14) & (x < .27) & (np.abs(y-y0) < .028) & (z > .3))
    chin_index = int(j[z[j].argmin()])
    chin = full[chin_index].astype(float)
    tips = {}
    for sign, side in [(-1,'R'),(1,'L')]:
        k = np.flatnonzero(sign*(y-y0) > 0)
        tips[side] = full[k[z[k].argmin()]].astype(float)
    crown = float(z.max())
    H = float(crown - chin[2])
    assert .59 < H < .625, (crown, chin, H)
    assert max(abs(t[2]) for t in tips.values()) < .005
    n, t = neck(v, f, y0, hair)
    l = locks(v, f, y0, chin[2], H)
    info = dict(vertices=len(full), section_vertices=len(v), section_triangles=len(f),
                all_vertices_world_xyz_f32_sha256=hashlib.sha256(full).hexdigest(),
                section_matches_full_by_index=True,
                bounds=[full.min(0).astype(float).tolist(), full.max(0).astype(float).tolist()],
                crown_z=crown, crown_source='mesh', chin_xyz=chin.tolist(), chin_vertex=chin_index,
                full_width_H=(float(y.max())-float(y.min()))/H, full_height_H=(crown-float(z.min()))/H,
                H=H, tips_xyz={s: p.tolist() for s,p in tips.items()},
                tips_below_chin_H={s: float((chin[2]-p[2])/H) for s,p in tips.items()},
                y_origin=y0, neck_samples=n, ceiling_samples=t, lock_sections=l, per_face_hair=hair is not None)
    (HOME/'geometry.json').write_text(json.dumps(info, indent=2)+'\n')
    print(info)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('file',type=Path,help='NumPy .npz with position and triangle arrays')
    ap.add_argument('--full',type=Path,help='NumPy .npy with the full set of world-space positions')
    ap.add_argument('--vertices',default='v')
    ap.add_argument('--triangles',default='f')
    ap.add_argument('--hair',default=None,help='Optional per-face binary hair flag key')
    args = ap.parse_args()
    full = np.load(args.full or args.file.with_name('head_all.npy'), allow_pickle=False, mmap_mode='r')
    with np.load(args.file, allow_pickle=False) as src:
        run(src[args.vertices], src[args.triangles], full, src['ids'], None if args.hair is None else src[args.hair])


if __name__ == '__main__':
    main()
