"""Compare the source-level integrated weight generator to the C3 local hinge."""
import sys
sys.dont_write_bytecode=True
from common import *
sys.path.insert(0,str(HERE.parents[1]/'src'))
import skin
def run(part):
    data=np.load(HERE/(part+'.npz'))
    p=data['v']
    distal={'forearm.L','twist.L','hand.L','palm.L'} if part=='elbow' else {'shin.L'}
    mask=np.zeros(len(p),dtype=bool)
    wd=np.zeros(len(p)); groups={}
    for ids,weights in skin.batches(p,'body'):
        mask[ids]=True
        for key,v in weights.items():
            groups[key]=groups.get(key,0)+int(np.count_nonzero(v))
            if key in distal: wd[ids]+=v
    assert mask.all()
    diff=np.abs(wd-data['w_C3_DQ'])
    return dict(region=part,vertices=len(p),counts=groups,distal_aliases=sorted(distal),abs_max=float(diff.max()),p99=float(np.quantile(diff,.99)),over_1e_6=int((diff>1e-6).sum()),worst_vertex=int(data['ids'][np.argmax(diff)]))
if __name__=='__main__':
    result={k:run(k) for k in SAMPLES}
    result['inputs']={str((p:=Path(mod.__file__)).relative_to(HERE.parents[1])):hashlib.sha256(p.read_bytes()).hexdigest() for mod in [skin,skin.arm,skin.legs]}
    print(result)
    out('integration.json',result)
