"""Read only the two original leg slices, two R2 leg slices, ledgers and JSON.

Run with python3 -B. No Blender, network, complete mesh or image processing.
"""
from pathlib import Path
import hashlib
import json
import sys
import numpy as np

HERE = Path(__file__).resolve().parent
BASE = HERE.parents[2]
E = BASE/'E02'
F = BASE/'E02-F01'
R = F/'continuation'
sys.dont_write_bytecode = True
sys.path.insert(0, str(E/'src'))
from measure import cross, report, hull


def read(path):
    return json.loads(path.read_text())


def digest(a):
    return hashlib.sha256(np.ascontiguousarray(a)).hexdigest()


def stance(points, center):
    v = np.vstack(points)
    z = float(v[:,2].min())
    contact = v[v[:,2] <= z+.00001].astype(float)
    H = hull(contact[:,:2])
    u = np.roll(H,-1,axis=0)-H
    v = np.asarray(center[:2])-H
    dist = (u[:,0]*v[:,1]-u[:,1]*v[:,0])/np.linalg.norm(u,axis=1)
    assert dist.min()>0
    return dict(foot_plane=z, sole_vertices=len(contact), hull=H.tolist(),
                uniform_body_centroid=center, margin=float(dist.min()),
                note='均匀体密度，含完整上颈、双手。不含可拆头与外部衣层。')


def sample(d):
    # E02-F01/src/source.py offsets the leg and foot cage face IDs so that
    # foot begins at 0. Cross-check this against the original E02 measurements.
    v, f = d['v'], d['f']
    faces = f[d['parent']>=0]
    p = v[np.unique(faces)]
    foot = dict(z_min=float(p[:,2].min()), **report(p.astype(float)))
    ankle = dict(z=.074, **report(cross(v,faces,.074)))
    # E01/research/feet/check.py uses each band's own minimum, including arch.
    samples = {}
    for label,(lo,hi) in dict(heel=(-.02,.03), arch=(.039,.045),
                              ball=(.06,.075), toes=(.085,.12)).items():
        q = p[(p[:,0]>=lo)&(p[:,0]<=hi)]
        z = q[:,2].min()
        q = q[q[:,2] < z+.00001].astype(float)
        samples[label] = dict(min_z=float(z), samples=len(q),center_BU=q.mean(0).tolist(),
                              bounds_BU=[q.min(0).tolist(), q.max(0).tolist()])
    return foot,ankle,samples


def check_pairs(model):
    rows = {}
    for line in (R/'records/frames.jsonl').read_text().splitlines():
        r = json.loads(line)
        if r['source_sha256']!=model or r['mode'] not in ('shoe','bare'):
            continue
        path = r['path']
        assert path not in rows
        assert hashlib.sha256((R/path).read_bytes()).hexdigest()==r['sha256']
        rows[path] = r
    assert len(rows)==36
    pairs = []
    for medium in ('color','clay'):
        for view in ('front','l45','l90','back','r90','r45'):
            for lower in (True,False):
                if lower and view not in ('front','l45','l90'):
                    continue
                a,b = ('boots','legs') if lower else ('shoe','bare')
                x,y = [rows[f'review/{medium}/{key}_{view}.png'] for key in (a,b)]
                assert x['mode']=='shoe' and y['mode']=='bare'
                assert x['sha256']!=y['sha256']
                assert all(x[k]==y[k] for k in ('w','h','camera','scale','matrix','samples'))
                pairs.append([x['path'],y['path']])
    return pairs


def main():
    source = read(R/'records/model.json')
    model = source['sha256']
    old = read(E/'records/bilateral.json')
    markers = read(E/'records/joints.json')
    build = read(R/'records/build.json')
    scene = read(R/'qa/reopened.json')
    body = read(R/'team/06/reopen-body.json')
    fw = read(R/'team/08/reopened.json')
    assert scene['pass_all'] and scene['sha256']==model and scene['footwear']
    assert body['ok'] and body['vertex_sha256']==scene['hashes']['xyz']
    assert body['face_sha256']==scene['hashes']['triangles']
    assert fw['passed'] and fw['source']==source['file'] and fw['switches']['restored']
    assert set(fw['evaluated'])=={x for x in scene['visible'] if x.startswith('E01.Court.')}
    assert len(fw['evaluated'])==16 and len(scene['visible'])==20
    assert all(fw['fields'][k]==scene['fields'][k] for k in ('E02 Cover','E02 Guard'))
    assert fw['switches']['restored_vertex_sha256']==body['vertex_sha256']
    assert fw['switches']['restored_corner_sha256']==scene['corner_indices']
    assert [x['bits'] for x in fw['switches']['samples']]==[0,12,16,32,60,63,255,0]
    counts = fw['switches']['counts_by_bit_value']
    assert all(x['hidden']==counts[x['bits']] for x in fw['switches']['samples'])
    assert len(counts)==256 and counts[0]==counts[12]==0 and counts[60]==counts[48]
    pairs = check_pairs(model)
    shots = read(E/'records/shots.json')
    paired = [k for k in shots if 'flat_'+k in shots]
    for k in paired:
        a,b = shots[k],shots['flat_'+k]
        assert (a['state'],b['state'])==('main','flat')
        assert all(a[j]==b[j] for j in ('m','scale','w','h'))

    points, original = [],[]
    foot,sections,samples,contact = {},{},{},{}
    for side in 'LR':
        with np.load(F/'work'/f'{side}.npz') as d:
            original.append(d['v'])
            before,ank,s0 = sample(d)
            assert before==old['foot'][side] and ank==old['sections'][f'ankle.{side}']
            for key,x in s0.items():
                prior = markers['support']['support_samples'][side][key]
                assert x['samples']==prior['samples']
                assert np.allclose(x['center_BU'],prior['center_BU'],atol=3e-8,rtol=0)
            indices = {k:d[k] for k in ('ids','f','parent','faces')}
        with np.load(R/'work'/f'reopen{side}.npz') as d:
            assert all(np.array_equal(d[k],v) for k,v in indices.items())
            assert digest(d['v'])==build['local'][side]['points']
            points.append(d['v'])
            foot[side],sections[f'ankle.{side}'],samples[side] = sample(d)
        regions = fw['geometry'][side]['support']['regions']
        contact[side] = {k:v['within_1e-5_BU'] for k,v in regions.items()}
        assert contact[side]['forefoot']==contact[side]['medial_ball']+contact[side]['lateral_ball']
    assert stance(original,old['stance']['uniform_body_centroid'])==old['stance']
    support = stance(points,body['uniform_volume_center_BU'])
    assert support['sole_vertices']==sum(contact[s][k] for s in 'LR' for k in ('heel','arch','forefoot','tips'))
    # Compare the new landmark JSON to the old engineering read-back only.
    # This does not assert the contents of a subsequently saved Blender file.
    integrated = read(HERE.parents[1]/'records/joints.json')
    assert integrated['calibration']['surface_sha256']==body['vertex_sha256']
    edits = {k for k,v in integrated['joints'].items() if v['xyz']!=markers['joints'][k]['xyz']}
    expected = {k+'.'+s for s in 'LR' for k in ('ball','heel','toe1.tip')}
    assert edits==expected==set(integrated['calibration']['changes'])
    assert len(integrated['joints'])==106 and integrated['proxies']==markers['proxies']
    for s in 'LR':
        refs = integrated['support']['support_samples'][s]
        source_regions = fw['geometry'][s]['support']['regions']
        for label,zone in [('heel','heel'),('ball','medial_ball'),('outer_ball','lateral_ball'),('toes','tips')]:
            assert refs[label]['samples']==contact[s][zone]
            assert np.allclose(refs[label]['center_BU'],source_regions[zone]['contact_center_BU'],rtol=0,atol=1e-9)
        for k in ('ball','heel'):
            assert integrated['joints'][k+'.'+s]['xyz']==refs[k]['surface_BU']
    record = dict(
        scope='R2 既有回读及局部坐标复算。集成工程另行核查。',
        source_model=source,units='BU',foot=foot,sections=sections,stance=support,
        calibrated_terminal_markers=sorted(edits), support_samples=samples, support_sample_rule='E01 四个 X 分区各自最低点以上 1e-5 BU，足弓最低点不代表接地。',
        within_1e_minus_5_BU_of_ground=contact, ground_rule='Z=0.018 BU 以上 1e-5 BU。前掌含内外两区。',
        mask_counts={str(k):counts[k] for k in (0,1,2,3,4,8,12,15,16,32,48,60,63,255)},
        switch_samples=fw['switches']['samples'],field_hashes=fw['fields'],
        seen_with_E02_flags={s:fw['geometry'][s]['visibility']['seen_with_shoe_if_kept_old_flags'] for s in 'LR'},
        seen_with_R2_flags={s:fw['geometry'][s]['visibility']['seen_with_shoe'] for s in 'LR'},
        E02_builtin_flat_pairs=paired,R2_verified_pairs=pairs)
    (HERE/'support.json').write_text(json.dumps(record,indent=2,ensure_ascii=False,allow_nan=False)+'\n')
    print('R2',len(pairs),'matched pairs,',support['sole_vertices'],'contact vertices, margin',support['margin'])
    print('E02 original pairs',paired)
    print('Original sampling bands', {s:{k:v['samples'] for k,v in samples[s].items()} for s in 'LR'})


if __name__=='__main__':
    main()
