"""Reconstruct both surfaces from the portable controls, independent of Blender/work/.
Only the attachments and CSV determine the positions. The source coordinates, build
patch and reopened model transform are used as references after reconstruction.
"""
import csv
import hashlib
import json
from pathlib import Path
import numpy as np

Q = Path(__file__).resolve().parent
A = Q.parent
L = A / 'research/locks'
C = A / 'research/physics/controls.csv'


def replay(links, csv_rows, side, original=False):
    """Return source vertex indices and static section interpolation in A02 world BU."""
    rows = [r for r in csv_rows if r['side'] == side]
    assert [int(r['node']) for r in rows] == list(range(81))
    assert [int(r['root_fixed']) for r in rows] == [1] + 80 * [0]
    field = 'rest_' if original else 'position_'
    centers = np.array([[float(r[field+a]) for a in 'xyz'] for r in rows])
    basis = np.array([[[float(r[f'R{i}{j}']) for j in range(3)] for i in range(3)] for r in rows])
    if original:
        basis[:] = np.eye(3)
    assert np.max(abs(basis @ basis.transpose(0,2,1) - np.eye(3))) < 1e-10
    assert np.min(np.linalg.det(basis)) > .999999999
    assert np.max(abs(np.linalg.norm(np.diff(centers,axis=0),axis=1) -
                      [float(r['next_ds_BU']) for r in rows[:-1]])) < 1e-10
    assert abs(sum(float(r['next_mass_fraction']) for r in rows[:-1])-1) < 1e-10

    select = links['labels'] == {'R': -1, 'L': 1}[side]
    k = links['interval'][select].astype(int)
    t = links['fraction'][select].astype(float)[:,None]
    off = links['offset_BU'][select].astype(float)
    assert k.min() >= 0 and k.max() < 80 and t.min() >= 0 and t.max() <= 1
    def sample(j):
        return centers[j] + np.einsum('nij,nj->ni',basis[j],off)
    return links['ids'][select], (1-t)*sample(k) + t*sample(k+1)


def main():
    loaded = json.loads((Q/'reopened.json').read_text())
    path = L/'patch.npz'
    h = hashlib.sha256(path.read_bytes()).hexdigest()
    assert loaded['locks']['patch_sha256'] == h
    assert loaded['locks']['patch_max_local_error'] == 0
    matrix = np.asarray(next(o['matrix'] for n,o in loaded['objects'].items() if 'D02' in n))
    with C.open(newline='') as stream:
        controls = list(csv.DictReader(stream))
    assert len(controls)==162
    report = {'model_sha256':json.loads((A/'records/reopened.json').read_text())['sha256'],
              'description':'Static coordinate replay from controls.csv and per-vertex attachments. Reference positions use the matrix in the reopened Blender file. No animation or solver at replay.',
              'files':{str(p.relative_to(A)):hashlib.sha256(p.read_bytes()).hexdigest()
                       for p in [C,L/'guides.npz',path,Q/'locks_original.npz']}}
    with np.load(L/'guides.npz') as links, np.load(path) as patch, np.load(Q/'locks_original.npz') as source:
        ids = links['ids']
        assert len(np.unique(ids))==len(ids)==loaded['locks']['vertices_changed']
        assert np.array_equal(ids,patch['ids']) and np.array_equal(source['ids'],ids)
        order = np.argsort(ids)
        for side in 'RL':
            rec = {}
            for rest in [True,False]:
                index, pos = replay(links,controls,side,rest)
                q = order[np.searchsorted(ids[order],index)]
                assert np.array_equal(ids[q],index)
                ref = source['xyz'] if rest else patch['co']
                world = ref[q].astype(float) @ matrix[:3,:3].T + matrix[:3,3]
                err = np.linalg.norm(pos-world,axis=1)
                rec['D02' if rest else 'A02'] = {'max_BU':float(err.max()),'rms_BU':float(np.mean(err**2)**0.5)}
                assert err.max()<1e-7
            report[side] = dict(nodes=81,vertices=len(index),errors=rec)
    assert report['R']['vertices']+report['L']['vertices']==len(ids)
    report['passed']=True
    (Q/'guide_replay.json').write_text(json.dumps(report,indent=2)+'\n')
    print({'R':report['R'],'L':report['L']})

if __name__=='__main__':
    main()
