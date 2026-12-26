"""Check the retained records without reloading Blender. Does not modify any files."""
from pathlib import Path
from itertools import combinations
import csv,hashlib,json,math
D=Path(__file__).resolve().parent
B=D.parents[1]
def read(p):return json.loads((D/p).read_text())
def sha(p):
    with p.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()
def main():
    spec=read('objects.json')
    root=B/'stageC2-5c'
    assert sha(root/'model'/spec['source'])==spec['sha256']
    assert sha(root/'records/unchanged.json')==spec['reference_sha256']
    host=read('host.json')
    objs=spec['objects']
    assert len(objs)==22 and sum(x['triangles'] for x in objs)==20124870
    assert host['source']==spec['sha256']
    assert host['host']['zero_area']==len(host['zero_area']['0'])==74
    assert all(not ids for k,ids in host['zero_area'].items() if k!='0')
    assert host['host']['self']['abnormal_pairs']==4
    assert all(z['lower_bound_BU']>0 for z in host['host_zero_vs_other_AABBs'])
    seg=read('segments.json')
    assert seg['sha256']==spec['sha256'] and len(seg['segments'])==4
    for x in seg['segments']:assert math.isclose(x['length_BU'],math.dist(*x['xyz']),abs_tol=1e-12)
    pairs=read('pairs.json')
    assert pairs['sha256']==spec['sha256'] and len(pairs['rows'])==231
    assert {(x['a'],x['b'])for x in pairs['rows']}==set(combinations(range(22),2))
    assert pairs['contact_pairs']==0
    with (D/'pairs.csv').open(encoding='utf-8-sig') as f:
        table=list(csv.reader(f))
    assert len(table)==232
    for row,txt in zip(pairs['rows'],table[1:]):
        a,b=[objs[row[k]] for k in ('a','b')]
        assert txt[2:4]==[a['name'],b['name']]
        d=math.sqrt(sum(max(0,l-s,h-t)**2 for l,s,h,t in zip(a['minimum'],b['maximum'],b['minimum'],a['maximum'])))
        assert math.isclose(d,row['AABB_distance_BU'],abs_tol=1e-12)
        assert row['safe_lower_bound_BU']>0
        if row['method']=='triangles':
            x=row['result']
            assert x['test']==txt[2:4] and x['contact_pairs']==0
            assert math.isclose(x['min_gap_BU'],math.dist(*x['points']),abs_tol=1e-12)
            assert math.isclose(float(txt[6]),x['min_gap_BU'],abs_tol=1e-12)
            if 'excluded_faces_lower_bound_BU' in x:assert x['min_gap_BU']<x['excluded_faces_lower_bound_BU']
        else:assert d>pairs['threshold_BU'] and not txt[6]
    q=read('parity.json')
    assert q['sha256']==spec['sha256'] and q['box_containments']==24 and q['samples']==120 and q['inside']==0
    sight=read('visibility.json')
    assert sight['sha256']==spec['sha256'] and sha(D.parent/'records/cameras.json')==sight['cameras_sha256']
    assert len(sight['samples'])==360 and len(sight['cameras'])==30
    attempts=[r for r in sight['samples'] if r['in_frame']]
    assert len(attempts)==168 and len({r['camera'] for r in attempts})==14
    for r in attempts:
        assert not r['visible']
        hit=r['first_from_camera']
        assert hit['face'] not in seg['affected_faces'] and hit['object_id']==0
        assert math.isclose(math.dist(r['xyz'],hit['xyz']),hit['distance_from_sample_BU'],abs_tol=1e-12)
        assert hit['distance_from_sample_BU']>.041
    clasp=read('clasp.json')
    assert clasp['sha256']==spec['sha256']
    for view in clasp['views']:
        assert sha(D.parent/'review/C25C/color'/(view['view']+'.png'))==view['file_sha256']
        vals=[row for row in view['central_5x5'] if row['y']==354]
        assert len(vals)==5 and all(row['counts_per_256']=={'-1':256} for row in vals)
        gap=next(row['end_y']-row['start_y'] for row in view['columns'][6]['spans'] if row['id']==-1)
        assert abs(gap-2.291)<.002
    print('Verified 30 cameras, 360 projections, and two clasp gaps.')
    print('Verified source digest, 22 objects, 231 unique rows, distances, samples and crossing records.')
if __name__=='__main__':main()

