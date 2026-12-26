"""Accumulate orientation failures over whole control cells and one-ring neighbors."""
import numpy as np,json
from derive import E,here,BITS,init
def train(studies=('training','supplement'),extra=False):
    E01=np.load(E/'work/cage.npz')
    Q=E01['base_q'];F=E01['f'];parent=E01['parent'];v=E01['v']
    m,L=init(write=False)
    admitted={}
    sets=[json.loads((here/(k+'.json')).read_text()) for k in studies]
    for key,bit in BITS.items():
        if key.startswith('glove'): continue
        failed=np.zeros(len(Q),bool)
        for trial in sets:
            if key in trial:
                failed[np.asarray(trial[key]['affected_controls'],'i')]=True
        original=(m[:,1]&bit)>0
        drop=failed.copy()
        if extra:
            touched=np.zeros(len(E01['base_v']),bool)
            touched[Q[failed]]=True
            drop|=touched[Q].any(1)
        if key.startswith('sock'):drop=original.copy()
        kept=original&~drop
        admitted[key]=np.flatnonzero(original&drop).tolist()
        print(key,int(original.sum()),'failed',int(failed.sum()),'kept',int(kept.sum()),'limits',
              v[np.unique(F[kept[parent]])].min(0)if kept.any() else '-',v[np.unique(F[kept[parent]])].max(0)if kept.any() else '-')
    return admitted
if __name__=='__main__':
    train(extra=False)
    protected=train(extra=True)
    flags,_=init(protected,False)
    np.savez_compressed(here/"intermediate.npz",flags=flags)
