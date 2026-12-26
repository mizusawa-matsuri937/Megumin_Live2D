"""Validate the static C26B evidence records against current source and part hashes."""
from pathlib import Path
import hashlib,json,math
D=Path(__file__).resolve().parent
def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def data(p):return json.loads((D/p).read_text())
def main():
    base=data('baseline.json')
    assert data('../../stageC2-6/records/reopened.json')['sha256']==base['sha256']
    clasp_hash=sha(D.parent/'clasp/bridge.npz')
    sole_hash=sha(D.parent/'soles/patch.npz')
    bridge=data('bridge_'+clasp_hash[:12]+'.json')
    ray=data('screen_'+clasp_hash[:12]+'.json')
    boot=data('soles_'+sole_hash[:12]+'.json')
    assert bridge['bridge']==ray['bridge']==clasp_hash and boot['patch']==sole_hash
    assert bridge['source']==ray['source']==boot['source']==base['sha256']
    assert bridge['self']['self']['abnormal_pairs']==bridge['self']['zero_area']==bridge['self']['duplicate_faces']==0
    assert bridge['self']['topology']['components']==1 and bridge['self']['edge_loops']['boundary_edges']==0
    assert set(bridge['pairs'])==set(map(str,range(22)))
    for row in bridge['pairs'].values():
        if 'surface' in row:
            rec=row['surface']
            assert rec['contact_pairs']==0 and rec['min_gap_BU']>0
            assert math.isclose(math.dist(*rec['points']),rec['min_gap_BU'],abs_tol=1.e-12)
            assert rec['min_gap_BU']<row.get('excluded_lower_bound_BU',1.)
        else:assert row['aabb_lower_bound_BU']>.015
    assert len(ray['views'])==2
    tested=0
    for view in ray['views']:
        assert view['before_center_gap_px']>2 and not view['after_center_gap_px']
        assert sum(r['new_background'] for r in view['central_5x5'])==0
        assert not view['central_5x2_background_64x64']
        tested+=len(view['central_5x5'])*256+view['central_5x2_total']
    assert tested==94720
    assert boot['identical_triangle_order'] and boot['unchanged_zero_face_ids']
    assert boot['max_abs_xy']==0 and boot['change']['normal_change_at_least_90']==0
    assert min(boot['modified_areas_to_other_21_AABB_lower_bound_BU'].values())>0
    assert boot['modified_areas_to_bridge_z_lower_bound_BU']>0
    assert not boot['new_contact']['left']['middle']['faces'] and not boot['new_contact']['right']['middle']['faces']
    for side in ['left','right']:
        chk=boot['new_contact'][side]
        assert chk['entire']['minimum_BU']==0
        for area in ['heel','forefoot']:
            assert chk[area]['geometric_components']==1 and chk[area]['upwards']==0 and chk[area]['area_BU2']>0
    for key in ['local','world']:
        section=boot[key];obj=section['mesh']
        assert section['omitted_faces_strictly_above']>section['affected_faces_max_z']
        assert not obj['self']['abnormal_pairs'] and not obj['zero_area'] and not obj['duplicate_faces']
    print('Verified both SHA-256s, all 22 comparisons,',tested,'ray samples and four sole contact areas.')
if __name__=='__main__':main()
