"""Check the reviewed final PNGs and locate the small skin-coloured detail below the chin."""
from pathlib import Path
import hashlib
import json
import sys

import numpy as np
from PIL import Image


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
NAMES = 'front half_front half_r45 half_r90 r90 back half_back match_face low nape jaw locks l45 l90'.split()
NAMES += 'napeL napeR under half_l135 half_r135 half_below'.split()


def load_record(name):
    return json.loads((ROOT / 'records' / name).read_text())


def check_frames(mode="color"):
    source = load_record('reopened.json')['sha256']
    records = {
        d['id']: d for d in map(json.loads, (ROOT/'records/render.jsonl').read_text().splitlines())
        if d['mode'] == mode
    }
    proof = {}
    for name in NAMES if mode == "color" else ["low", "under", "napeL", "napeR"]:
        d = records[name]
        p = ROOT / 'review' / mode / (name + '.png')
        assert d['model_sha256'] == source
        assert p == ROOT / d['path']
        assert hashlib.sha256(p.read_bytes()).hexdigest() == d['sha256']
        with Image.open(p) as im:
            im.verify()
        with Image.open(p) as im:
            im.load()
            assert im.size == (d['w'], d['h'])
            r, g, b = np.array(im.convert('RGB')).transpose(2, 0, 1)
            missing = int(((r > 240) & (g < 25) & (b > 240)).sum())
            black = int(((r < 3) & (g < 3) & (b < 3)).sum())
            proof[name] = dict(width=d['w'], height=d['h'], samples=d['samples'], frame=d['frame'],
                               magenta_pixels=missing, black_pixels=black, sha256=d['sha256'])
    assert len(set(i['sha256'] for i in proof.values())) == len(proof)
    return dict(source_sha256=source, images=proof)


def locate_ear():
    # Project the D02 head export only. Neck vertices cannot occupy the ear's +Y range.
    camera = next(s for s in load_record('shots.json') if s['id'] == 'low')
    first = np.array(load_record('assembly.json')['transform'])
    m = np.linalg.inv(np.array(camera['m'])) @ first
    data = np.load(ROOT/'work/head.npz')
    v, f, fi = data['v'], data['f'], data['fi']
    hair = np.load(ROOT/'work/head_hair.npy', mmap_mode='r')
    view = v @ m[:3, :3].T + m[:3, 3]
    pixels_per_bu = camera['w'] / camera['scale']
    assert camera['w'] == camera['h']
    view[:, 0] = camera['w']/2 + view[:, 0] * pixels_per_bu
    view[:, 1] = camera['h']/2 - view[:, 1] * pixels_per_bu
    points = [(1038.5, 580.5), (1025.5, 578.5), (1043.5, 589.5)]
    hits = {}
    for start in range(0, len(f), 100000):
        ft = view[f[start:start + 100000]]
        lo, hi = ft[:, :, :2].min(1), ft[:, :, :2].max(1)
        for x, y in points:
            idx = np.flatnonzero((lo[:, 0] <= x) & (lo[:, 1] <= y) & (hi[:, 0] >= x) & (hi[:, 1] >= y))
            a, b, c = ft[idx].transpose(1, 0, 2)
            ab, ac = b - a, c - a
            det = ab[:, 0]*ac[:, 1] - ab[:, 1]*ac[:, 0]
            with np.errstate(invalid='ignore', divide='ignore'):
                u = ((x-a[:, 0])*ac[:, 1] - (y-a[:, 1])*ac[:, 0]) / det
                w = ((y-a[:, 1])*ab[:, 0] - (x-a[:, 0])*ab[:, 1]) / det
            take = np.flatnonzero((u >= 0) & (w >= 0) & (u+w <= 1) & (np.abs(det) > 1.e-12))
            for i in take:
                depth = float(a[i, 2] + u[i]*ab[i, 2] + w[i]*ac[i, 2])
                if (x, y) in hits and depth <= hits[(x, y)][0]:
                    continue
                k = start + idx[i]
                pos = np.array([1-u[i]-w[i], u[i], w[i]]) @ v[f[k]]
                hits[(x, y)] = depth, pos, int(fi[k]), float(hair[k])
    old = load_record('D02.json')
    side = old['shots']['5']
    to_side = np.linalg.inv(np.array(side['m']))
    width, height = (old['render']['resolution_' + axis] for axis in 'xy')
    result = []
    for xy in points:
        _, pos, tri, red = hits[xy]
        world = first[:3, :3] @ pos + first[:3, 3]
        q = to_side[:3, :3] @ pos + to_side[:3, 3]
        projected = np.array([width/2, height/2]) + np.array([q[0], -q[1]])*height/side['ortho_scale']
        result.append(dict(pixel_low=xy, d02_xyz=pos.tolist(), world_xyz=world.tolist(),
                           d02_p90_xy=projected.tolist(), triangle_zero_based=tri, region_red=red))
    return result


if __name__ == '__main__':
    evidence = check_frames()
    evidence['clay'] = check_frames("clay")['images']
    for view, data in evidence['clay'].items():
        assert all(data[k] == evidence['images'][view][k] for k in ('width', 'height', 'frame'))
    if '--ear' in sys.argv:
        evidence['ear'] = locate_ear()
    print(json.dumps(evidence, indent=2))
