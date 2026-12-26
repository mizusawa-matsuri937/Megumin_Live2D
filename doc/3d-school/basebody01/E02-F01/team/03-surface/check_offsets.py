"""Verify additive world-coordinate offsets with the existing E02-F01 local collision method."""
from pathlib import Path
import sys
import tempfile
import json
import numpy as np

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.dont_write_bytecode=True
sys.path.append(str(ROOT/'src'))
sys.path.append(str(ROOT.parent/'E01'/'src'))
from sock import resock
import hair_check


def check(names):
    # Isolate even the short-lived compiler outputs from other workers.
    tempfile.tempdir=str(HERE)
    Mesh=hair_check._geom().Mesh
    shoes=np.load(ROOT/'work/shoes.npz')
    result={key:{} for key in names}
    for side,sign in zip('LR',[1,-1]):
        g=np.load(ROOT/'work'/f'{side}.npz')
        a=np.load(ROOT/'work'/f'fit{side}.npz')
        garments={}
        for key in shoes.files:
            if not (key.endswith('__v') and f'Court.{side} ' in key):
                continue
            name=key[:-3]
            v=resock(shoes[key],sign) if 'Ankle' in name else shoes[key]
            garments[name]=Mesh(v,shoes[name+'__f'])
        for key in names:
            delta=np.load(HERE/f'{key}.npz')[side]
            v=a['v']+delta
            s=Mesh(v,g['f'])
            checks=dict(self=s.check(s,ignore_shared=True,overlap_only=True))
            checks.update({n:s.check(ob) for n,ob in garments.items()})
            result[key][side]=checks
            print(key,side,'contacts',sum(r['contacts'] for r in checks.values()),
                  'cross',sum(r['cross'] for r in checks.values()),
                  'mBU', {n.split(' | ')[-1].split(' · ')[0]:round(r['distance_BU']*1e3,6)
                          for n,r in checks.items() if 'distance_BU'in r}, flush=True)
    for key,o in result.items():
        (HERE/f'{key}_checks.json').write_text(json.dumps(o,ensure_ascii=False,indent=2)+'\n')
    assert not any(r['contacts'] or r['cross'] for o in result.values() for c in o.values() for r in c.values())


if __name__=='__main__':
    check(sys.argv[1:] or ['soft','strong','polish','satin','sole'])
