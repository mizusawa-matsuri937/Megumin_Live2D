"""Export the static rest and posed guide for future dynamic implementation.
All coordinates are in A02 world BU. The editable D02 object stores local vertices."""
import csv,hashlib,json
from pathlib import Path
import numpy as np
Q=Path(__file__).resolve().parent
L=Q.parent/'locks'
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def main():
    data=json.loads((L/'equilibrium.json').read_text())
    replay=json.loads((Q/'virtual_work.json').read_text())
    proof=json.loads((Q/'final.json').read_text())
    assert proof['patch_sha256']==replay['patch_sha256']==sha(L/'patch2.npz')
    assert replay['equilibrium_sha256']==sha(L/'equilibrium.json')
    head=['side','node','root_fixed','arc_BU','next_ds_BU','next_mass_fraction']
    head += [p+k for p in ('rest_','position_','unit_tangent_')for k in 'xyz']+['R'+str(i)+str(j) for i in range(3) for j in range(3)]
    rows=[]
    for side in 'RL':
        r=data[side]
        rest=np.asarray(r['source_centre_BU'])
        pos=np.asarray(r['centres_BU'])
        rot=np.asarray(r['orientation_frames'])
        mass=np.asarray(r['mass_fraction'])
        ds=np.linalg.norm(np.diff(rest,axis=0),axis=1)
        chord=np.linalg.norm(np.diff(pos,axis=0),axis=1)
        assert np.max(abs(ds-chord))<1e-12 and abs(mass.sum()-1)<1e-10
        assert np.allclose(rot[0],np.eye(3)) and np.array_equal(rest[0],pos[0])
        assert np.max(abs(np.linalg.det(rot)-1))<1e-10
        t=np.gradient(pos,axis=0);t/=np.linalg.norm(t,axis=1)[:,None]
        assert np.all(t[:,2]<0.)
        s=np.r_[0.,np.cumsum(ds)]
        for i in range(len(rest)):
            row=[side,i,int(i==0),s[i],ds[i] if i<len(ds) else '',mass[i] if i<len(mass) else '',*rest[i],*pos[i],*t[i],*rot[i].ravel()]
            assert len(row)==len(head)
            rows.append(row)
    with (Q/'controls.csv').open('w',newline='') as out:
        w=csv.writer(out);w.writerow(head);w.writerows(rows)
    print('Guide nodes',len(rows))
if __name__=='__main__':main()
