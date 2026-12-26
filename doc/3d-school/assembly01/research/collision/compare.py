"""Compare preserved first neck patch measurements with the final surface."""
from pathlib import Path
from hashlib import sha256
import numpy as np
import json
base=Path(__file__).resolve().parent
def compare():
    previous=json.loads((base/'patch1.json').read_text())
    current=json.loads((base/'final.json').read_text())
    p=base.parent/'neck'
    for conditions,name in [(previous,'patch1.npz'),(current,'patch.npz')]:
        assert sha256((p/name).read_bytes()).hexdigest()==conditions['sha256_patch']
    assert previous['matrix']==current['matrix']
    assert previous['pivot']==current['pivot']
    assert len(previous['rotations'])==len(current['rotations'])==102
    u=np.load(p/'patch1.npz');v=np.load(p/'patch.npz')
    assert np.array_equal(u['ids'],v['ids'])
    delta=np.linalg.norm(u['v'].astype('f8')-v['v'],axis=1)
    changed_distances={}
    for s,groups in current['static'].items():
        for k,t in groups.items():
            diff=t['distance_BU']-previous['static'][s][k]['distance_BU']
            if diff:changed_distances[s+' / '+k]=diff
    return dict(sha256_patch1=previous['sha256_patch'],sha256_patch2=current['sha256_patch'],
        vertices_changed=int(np.count_nonzero(delta)),max_displacement_BU=float(delta.max()),
        shifts_in_static_head_body_distances_BU=changed_distances,
        shift_in_static_neck_collar_distance_BU=current['neck']['after']['collar']['distance_BU']-previous['neck']['after']['collar']['distance_BU'],
        identical_pose_results=sum(a==b for a,b in zip(previous['rotations'],current['rotations'])),
        first_collision_angles_unchanged=previous['first_sample_with_contact']==current['first_sample_with_contact'])
if __name__=='__main__':print(json.dumps(compare(),indent=2))
