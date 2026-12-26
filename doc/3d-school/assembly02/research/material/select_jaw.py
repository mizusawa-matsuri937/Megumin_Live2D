"""Create a reusable D02 face / C26B vertex selection from measured source meshes."""
import json,hashlib
from pathlib import Path
import numpy as np

ROOT=Path(__file__).resolve().parent
A=ROOT.parents[1]
W=A/'work'
DST=ROOT/'jaw_subset.npz'
PADDING=.012

def select():
    M=np.array(json.loads((A/'records/transforms.json').read_text())['fit'])
    b=np.load(W/'body01.npz')
    bxyz,bf,bmat,bids=b['v'],b['f'],b['mat'],b['ids']
    assert b['names'][22].endswith('| neck')
    exclusive=np.zeros(len(bxyz),dtype=bool)
    exclusive[bf[bmat==22]]=True
    exclusive[bf[bmat!=22]]=False
    ids=np.flatnonzero(exclusive)
    # All possible neighbours of a skin vertex within radius must overlap
    # the padded world-space neck envelope. Retain crossing triangles.
    original=bxyz[ids]
    low=original.min(0)-PADDING
    high=original.max(0)+PADDING
    n=ROOT.parent/'neck/patch.npz'
    if n.exists():
        neck=np.load(n)
        assert np.isin(neck['ids'],bids[ids]).all()
        low=np.minimum(neck['v'].min(0)-PADDING,low)
        high=np.maximum(neck['v'].max(0)+PADDING,high)
    # Leave room for the revised upper neck where its nape enters beneath the rear hair.
    low=np.minimum(low,np.array([-.005,-.039,.904]))
    high=np.maximum(high,np.array([.091,.039,1.035]))
    h=np.load(W/'head.npz')
    red=np.load(W/'head_hair.npy')
    f=h['f']; xyz=h['v']@M[:3,:3].T+M[:3,3]
    assert len(f)==len(red)
    chosen=red<=.5
    for j in range(3):
        chosen&=(xyz[:,j]>=low[j])[f].any(1)
        chosen&=(xyz[:,j]<=high[j])[f].any(1)
    pick=h['fi'][chosen]
    face=h['ids'][f[chosen]]
    assert len(pick)>1000 and np.max(red[chosen])<=.5
    keep_ids=bids[ids]
    assert len(keep_ids)>20000
    # Store original face IDs and a hash to check the loaded topology.
    fingerprint=hashlib.sha256(np.ascontiguousarray(face,'<i4').tobytes()).hexdigest()
    temp=ROOT/'temp_subset.npz'
    np.savez_compressed(temp,heads=pick,neck=keep_ids,head_topology=fingerprint,low=low,high=high,
                        fit=M,radius_max=PADDING)
    temp.replace(DST)
    metadata=dict(fit=M.tolist(),expanded_neck_bounds=[low.tolist(),high.tolist()],radius_max=PADDING,
                  jaw_face_count=len(pick),neck_vertex_count=len(keep_ids),red_max=float(np.max(red[chosen])),
                  face_sha256=fingerprint,neck_id_sha256=hashlib.sha256(keep_ids.tobytes()).hexdigest())
    (ROOT/'selection.json').write_text(json.dumps(metadata,indent=2)+'\n')
    print(metadata)
if __name__=='__main__':select()
