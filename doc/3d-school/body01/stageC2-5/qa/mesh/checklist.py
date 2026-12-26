"""Export every pair from the P5 static inspections, only for matching sources."""
from pathlib import Path
import csv
import hashlib
import itertools
import json
import math

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
STAGE = HERE.parents[1]
LABELS = {
    'carrier':'躯干与保留原身', 'binding':'绳下贴边', 'blade':'领带带身', 'mantle':'披肩',
    'seat':'扣背承托', 'gold':'圆扣', 'knot':'领带结', 'stand':'领下系带',
    'collar':'翻领与领座', 'tailR':'角色右垂带', 'tailL':'角色左垂带',
    'cord.0':'编绳第一股', 'cord.1':'编绳第二股',
}

def read(name):
    return json.loads((HERE/name).read_text())

def main():
    parts = read('p5_c7b042e3399a.json')
    against = read('carrier_713a01a63fa2.json')
    base = read('carrier_9d96df681bd3.json')
    hashes = dict(base['inputs'])
    for info in parts['inputs'].values():
        hashes[str((STAGE/info['file']).relative_to(ROOT))] = info['sha256']
    assert hashes == against['inputs']
    for path, want in hashes.items():
        with (ROOT/path).open('rb') as stream:
            assert hashlib.sha256(stream.read()).hexdigest() == want, path
    tests = parts['pair_checks'] + list(against['parts'].values())
    assert len(tests) == 78
    assert {frozenset(t['test']) for t in tests} == {frozenset(t) for t in itertools.combinations(LABELS,2)}
    assert len(parts['self_checks']) == 12
    assert sum(x['triangles'] for x in parts['self_checks'].values()) == 2058732
    for mesh in parts['self_checks'].values():
        assert mesh['zero_area'] == mesh['duplicate_faces'] == mesh['self']['abnormal_pairs'] == 0
        topo = mesh['topology']
        assert topo['components'] == 1 and not topo['with_open_boundary'] and not topo['same_direction_pairs']
        assert set(topo['edge_incidence']) == {'2'}
    data = []
    for row in sorted(tests,key=lambda t:t['min_gap_BU']):
        a,b = row['test']
        d = row['min_gap_BU']
        assert row['contact_pairs'] == 0 and d > 0 and abs(math.dist(*row['points']) - d) < 1e-11
        if 'omitted_faces_lower_bound_BU' in row:
            assert d < row['omitted_faces_lower_bound_BU']
        side = []
        for name,face,p in zip([a,b],row['closest_pair'],row['points']):
            side += [name, LABELS[name], face['zone'], face['face'], *[f'{x:.12f}' for x in p]]
        data.append([f'{d:.12f}',row['crossings'],row['coplanar_overlap'],row['touch'],*side])
    with (HERE/'checklist.csv').open('w',encoding='utf-8-sig',newline='') as stream:
        writer=csv.writer(stream)
        writer.writerow(['净距_BU','穿透面组','共面重叠面组','贴触面组']+
            [k+'_'+v for k in 'AB' for v in ['编号','部件','zone','源面ID','X','Y','Z']])
        writer.writerows(data)
    print(len(data),'unique pairs verified. Source hash checks passed.')

if __name__=='__main__':
    main()
