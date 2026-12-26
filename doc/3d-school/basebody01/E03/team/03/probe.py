"""Cross-check upper-body flexion on the N01 readback patch."""
from local import *
from neck import candidate, weights
import sys

with np.load(R/'work/readback.npz') as d:
    v0,f,ids,faces=[d[k] for k in ['v','f','ids','faces']]
assert hashlib.sha256(v0).hexdigest()==json.loads((R/'qa/reopened.json').read_text())['neck']['xyz']
v0=v0.astype(float)
with np.load(R/'work/shirt.npz') as d:
    sv,sf,sids,sfaces=[d[k] for k in ['v','f','ids','faces']]
assert np.array_equal(sv,np.load(B/'E01/work/support_K.npz')['shirt_v'][sids])
seam=(v0[:,2]>=.956)
Mesh=mesh_class()

def evaluate(label,angles,shares=SHARES,mode='dq',check_self=True):
    m=matrices(angles,shares)
    w=np.stack(list(candidate(v0,label).values()),axis=1)
    sw=np.stack(list(candidate(sv,label).values()),axis=1)
    co=dual if mode=='dq' else linear
    v=co(v0,w,m)
    s=co(sv,sw,m)
    a=Mesh(v,f)
    b=Mesh(s,sf)
    g=a.check(b)
    h=a.check(a,ignore_shared=True,overlap_only=True) if check_self else {}
    metrics=check(v,f,v0,m,w)
    rigid=transform(m[-1],v0[seam])
    return dict(label=label,mode=mode,rot=angles,mesh=metrics,collar_contacts=g['contacts'],collar_gap_BU=g['distance_BU'],
                seam_lock_max_BU=float(np.linalg.norm(v[seam]-rigid,axis=1).max()),self_contacts=h.get('contacts'))

if __name__=='__main__':
    rows=[]
    for label in ['A','B','C']:
        for ang in [(0,0,0),(0,0,45),(0,30,0),(0,-20,0),(20,0,0),(0,10,30)]:
            a=evaluate(label,ang)
            print(label,ang,'contacts',a['collar_contacts'],a['self_contacts'],'gap %.6f'%a['collar_gap_BU'],'seam %.1e'%a['seam_lock_max_BU'],{k:round(v,4) for k,v in a['mesh'].items() if k not in ('min_area_BU2','nonpositive_normal_dots')},flush=True)
            rows.append(a)
    (HERE/'comparison.json').write_text(json.dumps(rows,indent=1,ensure_ascii=False)+'\n')
