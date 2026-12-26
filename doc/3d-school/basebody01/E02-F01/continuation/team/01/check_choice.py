"""Verify the two chosen lateral strips against the exact web + 86% tip sum."""
from tip import HERE, plate_halo, load, json, np


def check(side):
    g = load('work/reopen', side)
    sample = load('continuation/work/chosen', side)
    reopened = load('continuation/work/reopen', side)
    checked = ['v', 'q', 'f', 'ids', 'uvw', 'nail']
    assert all(np.array_equal(sample[k], reopened[k]) for k in checked)
    assert all(np.array_equal(sample[k], g[k]) for k in ('q', 'ids'))
    with np.load(HERE/'tip.npz') as added, np.load(HERE.parent/'03/web.npz') as web:
        mask = added[side].any(1)
        prior = g['v'].astype(float)+web[side]
        expected = (prior+.86*added[side]).astype('f')
    assert np.array_equal(expected[mask], sample['v'][mask])
    assert not (plate_halo(sample) & mask).any()
    diff = sample['v'][mask]-prior[mask]
    assert not diff[:, [0, 2]].any()
    return dict(source=sample['path'], sha256=sample['sha256'], weight=.86,
                readback=reopened['path'], readback_sha256=reopened['sha256'], identical_fields=checked,
                tested_vertices=int(mask.sum()), equal=True, overlaps_new_plate_halo=0,
                max_additional_BU=float(np.max(abs(diff))))


if __name__ == '__main__':
    result = {s:check(s) for s in 'LR'}
    print(result)
    (HERE/'chosen.json').write_text(json.dumps(result, indent=2, allow_nan=False)+'\n')
