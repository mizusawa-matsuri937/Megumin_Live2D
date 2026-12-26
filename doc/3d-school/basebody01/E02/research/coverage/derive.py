"""Register actual controls and open-edge inset limits on the subdivided cage."""
from pathlib import Path
import numpy as np,json,runpy,hashlib
here=Path(__file__).resolve().parent
E=here.parents[1]; E1=E.parent/'E01'
api=runpy.run_path(str(E/'src/coverage.py'))
BITS=api['BITS']
def digest(v):
    return hashlib.sha256(np.ascontiguousarray(v).view(np.uint8)).hexdigest()
def init(protected=None,write=False):
    src=np.load(E/'work/cage.npz'); rule0=np.load(E1/'research/rig/masks_K.npz')
    cov=json.loads((E1/'research/rig/coverage.json').read_text())['K']
    user=json.loads((here/'openings.json').read_text())['limits']
    v,f,p,r=(src[k] for k in ('v','f','parent','region'))
    assert digest(src['base_q'])==cov['cage']['faces_sha256'] and digest(src['base_v'])==cov['cage']['vertex_sha256']
    reg=rule0['region_by_face']
    assert np.array_equal(r,reg[p]) and np.all(np.bincount(p)==32)
    flags=np.zeros((len(reg),3),'u1');flags[:,0]=reg
    m=flags[:,1];g=flags[:,2]
    for key in ('shirt','shorts'):
        m[rule0[key+'_interior']]|=BITS[key]
        g[rule0[key+'_guard']]|=BITS[key]
    lo=np.full(len(reg),np.inf);hi=np.full(len(reg),-np.inf)
    np.minimum.at(lo,p,v[f,2].min(1));np.maximum.at(hi,p,v[f,2].max(1))
    for s,offset in [('L',10),('R',20)]:
        region=(reg==offset+7)|(reg==offset+8)
        a='sock.'+s;b='shoe.'+s
        sl,sh=user[a]['inside']
        for key,eligible,protected0 in [
           (a,(lo>sl)&(hi<sh),(hi>=user[a]['bottom']-.008)&(lo<=user[a]['top']+.008)),
           (b,hi<user[b]['below'],lo<=user[b]['max_collar_Z']+.007)]:
            valid=region&eligible
            m[valid]|=BITS[key]
            g[region&protected0&~eligible]|=BITS[key]
    if protected:
        for key,ids in protected.items():
            bit=BITS[key]; ids=np.asarray(ids,'i')
            m[ids]&=255^bit;g[ids]|=bit
    assert not np.any(g&m)
    if write: np.savez_compressed(here/'rules.npz',flags=flags)
    return flags,user
if __name__=='__main__':
    flags,limits=init()
    for k,b in BITS.items():print(k,np.count_nonzero(flags[:,1]&b),np.count_nonzero(flags[:,2]&b))
