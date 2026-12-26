"""Reproduce the upper-neck silhouette diagnostic from mesh edge-plane intersections.

Uses the read-only exports made by src/probe.py and the current neck patch.
No camera-dependent geometry changes or post-processing are performed.
"""
import hashlib
import json
from pathlib import Path

import numpy as np

Q = Path(__file__).resolve().parent
A = Q.parent
WIDTH, TARGET_Z, SCALE = 1040, 0.941, 0.159
ROWS = np.arange(420,537,2)


def profile(v, f):
    points = v[f]
    edges = np.concatenate([points[:,[k,(k+1)%3]] for k in range(3)])
    low, high = edges[:,:,2].min(1), edges[:,:,2].max(1)
    rows = []
    for pixel_y in ROWS:
        z = TARGET_Z + (0.5 - pixel_y/WIDTH)*SCALE
        a,b = edges[(low<z)&(high>=z)].transpose(1,0,2)
        t = (z-a[:,2])/(b[:,2]-a[:,2])
        p = a + (b-a)*t[:,None]
        left, right = p[np.argmax(p[:,1])], p[np.argmin(p[:,1])]
        rows.append([float(pixel_y),float(z),float(520+WIDTH*right[1]/SCALE),float(520+WIDTH*left[1]/SCALE)])
    return np.array(rows)


def audit():
    data = np.load(A/'work/body01.npz')
    path = A/'research/neck/patch.npz'
    patch = np.load(path)
    f = data['f'][data['mat']==22]
    v = data['v'].astype(np.float64)
    ids = data['ids']
    indices = np.searchsorted(ids,patch['ids'])
    assert np.array_equal(ids[indices],patch['ids'])
    before = profile(v,f)
    v[indices] = patch['v']
    after = profile(v,f)
    result = dict(camera='jaw', target_z=TARGET_Z, ortho_scale=SCALE, width=WIDTH,
                  patch_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                  columns=['image_y','world_z','character_right_image_x','character_left_image_x'])
    for label,q in [('C26B',before),('fitted',after)]:
        subset = q[(q[:,0]>=440)&(q[:,0]<=500)]
        extra = {}
        for col,side,sign in [(2,'right',-1),(3,'left',1)]:
            curve = subset[:,col]
            line = np.linspace(curve[0],curve[-1],len(curve))
            diff = sign*(curve-line)
            i = diff.argmax()
            extra[side] = dict(max_outward_px=float(diff[i]),image_y=int(subset[i,0]),
                               world_z=float(subset[i,1]))
        result[label] = dict(deviation_from_chord_y440_to_500=extra,sections=q.tolist())
        print(label,extra)
    (Q/'neck_contour.json').write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n')


if __name__=='__main__':
    audit()
