"""Independent, low-memory probe of the current point field on local N01 patches.
Reads no .blend file. Each region released before the next. No model QA claims.
"""
from pathlib import Path
import hashlib, json, sys, time
import numpy as np
from types import SimpleNamespace as NS
import audit as a

HERE=Path(__file__).resolve().parent
E=HERE.parents[1]
sys.path.insert(0,str(E/'src'))
import skin

def signature(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
class Mock:
    def __init__(self,data):self.data=data
    def foreach_get(self,key,x):x[:]=self.data.ravel()
    def __len__(self):return len(self.data)

def field(v):
    groups=[k for k in a.SPEC if a.SPEC[k]['deform']]
    d=np.zeros((len(v),len(groups)),'f')
    c=np.zeros(len(v),'u1')
    for ids,w in skin.batches(v,'body'):
        c[ids]+=1
        for n,u in w.items():d[ids,groups.index(n)]=u
    assert np.all(c==1)
    return groups,d
def probe_patch(name):
    with np.load(E/'work'/(name+'.npz')) as z:
        v=z['v'];f=z['f'];ids=z['ids'];faces=z['faces']
    if name=='arms':
        selected=(v[:,2]>.613)[f].all(1)
        f=f[selected];faces=faces[selected]
        actual=np.unique(f);v=v[actual];ids=ids[actual]
        f=np.searchsorted(actual,f).astype('i')
    groups,d=field(v)
    a1,b1=np.nonzero(d)
    off=np.r_[0,np.cumsum(np.bincount(a1,minlength=len(v)))].astype('u4')
    e=np.stack([f.ravel(),np.roll(f,-1,axis=1).ravel()],axis=1)
    e.sort(axis=1);e=np.unique(e.view('u8').reshape(-1)).view('i').reshape(-1,2)
    mesh=NS(vertices=v,edges=Mock(e))
    stat=a.continuity(mesh,off,b1.astype('u4'),d[a1,b1])
    n=stat['max_edge_ids'];stat['max_global_vertex_ids']=ids[n].tolist()
    stat['incident_global_faces']=faces[((f==n[0]).any(1))&((f==n[1]).any(1))].tolist()
    stat['max_edge_v']=v[n].tolist()
    stat['max_weights']=[{groups[j]:float(d[i,j]) for j in np.nonzero(d[i])[0]} for i in n]
    stat['vertices']=len(v);stat['triangles']=len(f)
    stat['weight_err']=float(np.max(np.abs(d.sum(1,dtype='d')-1)))
    stat['peak_influences']=int(np.max(np.diff(off)))
    return stat

def probe_hand(side):
    with np.load(E/'work'/('hand'+side+'.npz')) as z:
        v=z['v'][::11].copy()
        ids=z['ids'][::11].copy()
    core=a._digit_core(v,side)
    result={}
    for j,digit in enumerate(a.DIGITS,1):
        selected=core==j
        groups,d=field(v[selected])
        own=d[:,[k for k,n in enumerate(groups) if n.startswith(digit+'.')]].sum(axis=1)
        other=d[:,[k for k,n in enumerate(groups) if n.split('.')[0] in a.DIGITS and not n.startswith(digit+'.')]].sum(axis=1)
        wrong=(other>.05)|(own<.5)
        result[digit]=dict(core_samples=len(own),over_threshold=int(wrong.sum()),wrong_max=float(other.max()),
                           own_min=float(own.min()),first_global_vertex_ids=ids[selected][wrong][:5].tolist())
    return result

def main():
    st=time.monotonic()
    data=dict(method='Local N01 NPZ, current Python field before Blender transfer. Arm clip all corners Z>.613. Hand sample every 11th extracted vertex. Each surface patch uses unique edges of actual triangulation, including internal quad diagonals. Prefix and point ids map to E03/work.',
              patches={},hand={},provenance={Path(m.__file__).name:signature(m.__file__) for m in (skin,skin.hands,skin.legs,skin.feet,skin.arm,skin.shoulder,skin.spine,skin.neck,a)})
    for k in ['shoulder','arms','spine','legs','feet']:
        q=probe_patch(k);data['patches'][k]=q
        print(k,q['max'],q['over_025'],q['over_050'],q['max_weights'])
    for side in 'LR':
        d=probe_hand(side);data['hand'][side]=d;print(side,d)
    data['elapsed_s']=time.monotonic()-st
    (HERE/'partition_qa.json').write_text(json.dumps(data,ensure_ascii=False,allow_nan=False,indent=2)+'\n')
if __name__=='__main__': main()
