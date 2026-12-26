"""Offline data integrity check, read-only. Run after the final reopen pass."""
from pathlib import Path
import numpy as np,json,hashlib,re
import xml.etree.ElementTree as ET
here=Path(__file__).resolve().parent
E=here.parents[1]
def read(name):
    return json.loads((here/name).read_text())
def sha(a):
    return hashlib.sha256(np.ascontiguousarray(a).view(np.uint8)).hexdigest()
def main():
    for target in re.findall(r'\]\(([^)]+)\)', (here/'README.md').read_text()):
        assert (here/target).exists(),target
    c=read('coverage.json');j=read('../../records/joints.json');b=read('balance.json')
    w=read('wardrobe.json');hg=read('../hand/joints.json');t=read('transport.json')
    rig=read('../../qa/reopened.json')['rig']
    assert rig['ok'] and rig['objects']==dict(marker=106,link=105,proxy=18)
    assert rig['all_hidden_from_render'] and rig['min_transform_determinant']>.99998
    assert rig['max_position_error_BU']<.000002
    assert len(w['modules'])==27
    for k in ['K','S']:
        m=read('margin_'+k+'.json')
        assert m['coordinates_sha256']==b[k]['coordinates_sha256']==c[k]['evaluated'][0]['vertices_sha256']
        assert m['source_sha256']==j['sources']['src/joints.py']
        assert sum(u['outside'] for u in m['proxy_checks'].values())==0
        assert sum(u['points'] for u in m['proxy_checks'].values())==8028
        assert len(m['marker_clearance_BU'])==56 and min(m['marker_clearance_BU'].values())>0
        assert sum(v.get(p,{}).get('pairs',0) for v in m['proxy_checks'].values() for p in
                   ['trunk_buried','plug_buried'])==6203
        assert not any(v.get(p,{}).get('not_internal',0) for v in m['proxy_checks'].values() for p in
                       ['trunk_buried','plug_buried'])
        assert set(x for x,v in m['proxy_checks'].items() if v['raw_trunk_intersections'])=={'neck','forearm.L','forearm.R'}
        assert len(c[k]['pieces']['shirt']['edge_anchors'])+len(c[k]['pieces']['shorts']['edge_anchors'])==28
        assert w['body'][k]==c[k]['cage'] and b[k]['positive_inward_test']
        assert len(w['validation']['invalid_sets_rejected'][k])==6
        assert rig['rest_regions_and_cage_faces'][k]==dict(body=6544,pieces=dict(shirt=896,shorts=768))
        with np.load(here/f'masks_{k}.npz') as a:
            assert sha(a['region_by_face'])==c[k]['cage']['region_sha256']
            assert sha(a['shirt_interior']|a['shorts_interior'])==c[k]['round_trip'][2]['mask_sha256']
            for key in ['shirt','shorts']:
                assert not (a[key+'_interior']&a[key+'_guard']).any()
                assert sha(a[key+'_cage_face'])==c[k]['pieces'][key]['face_map_sha256']
        support=E/f'work/support_{k}.npz'
        if support.is_file():
            with np.load(support) as data:
                for ob in c[k]['evaluated']:
                    assert sha(data[ob['object']+'_v'])==ob['vertices_sha256']
                    assert sha(data[ob['object']+'_f'])==ob['faces_sha256']
    for path,dig in j['sources'].items():
        assert hashlib.sha256((E/path).read_bytes()).hexdigest()==dig,path
    assert max(abs(np.asarray(v)-hg['poses'][m]['L']['world_BU'][key]).max()
                for m,d in j['left_hand_landmarks'].items() for key,v in d.items())<1e-8
    assert len(t['frames'])==89 and len(t['chain_roll'])==64
    assert max(abs(e['transported_roll_deg']) for e in t['chain_roll'].values())<1e-9
    for name in ('hand','coverage','landmarks'):
        ET.parse(here/(name+'.svg'))
        assert (here/(name+'.png')).read_bytes()[:8]==b'\x89PNG\r\n\x1a\n'
    print('E01 rig data OK: 229 objects, K/S coverage, 3 left-hand samples, 18 proxies, 27 module records')
if __name__=='__main__':main()
