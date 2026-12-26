"""Formal additional view checks, linked to the Blender render ledger."""
from final import collect
from project import HERE, RECORDS, ASSEMBLY, PATHS, CAMERAS
from sample import patch, delta, measure
from comparison import boundary
from pathlib import Path
import hashlib
import json
import numpy as np
from PIL import Image

MATCH = {
    'match_face':('face',{'cheek_R':(339,786),'cheek_L':(761,786),'chin':(550,1015),'jaw':(440,944),'iris':(347,695),'hair':(510,150),'locks':(216,1165)}),
    'match_front':('front',None), 'match_m45':('m45',None),'match_p45':('p45',None)
}

def exact(image,view,xy,shot,T):
    """Original and mounted cameras follow the same eye line, with scaled optics."""
    from sample import BASE, D
    from project import PROJECTS
    source=PATHS['D02']/(view+'.png')
    samples=xy or BASE['D02/'+view]
    original=measure(source,samples)
    w,h=original['size']
    x,y=shot['w'],shot['h']
    assert w*y==x*h
    cam=PROJECTS['D02']['shots'][{'front':'1','m45':'2','p45':'3','face':'9'}[view]]
    scale=np.linalg.norm(T[:3,0])
    check=T@np.asarray(cam['m'])
    check[:3,:3]/=scale
    np.testing.assert_allclose(check,shot['m'],atol=1.e-5,rtol=0)
    assert abs(scale*cam['ortho_scale']-shot['scale'])<1.e-6
    positions={k:[round((a+.5)*x/w-.5),round((b+.5)*y/h-.5)] for k,(a,b) in samples.items()}
    result=measure(image,positions)
    result['reference']=original
    result['change_vs_ref']={k:delta(v,original['spots'][k]) for k,v in result['spots'].items()}
    return result


def inspect():
    shots={row['id']:row for row in json.loads((RECORDS/'shots.json').read_text())}
    T=np.array(json.loads((RECORDS/'assembly.json').read_text())['transform'])
    model=json.loads((RECORDS/'reopened.json').read_text())['sha256']
    records={row['id']:row for row in (json.loads(line) for line in (RECORDS/'render.jsonl').read_text().splitlines())
             if row['mode']=='color' and row['model_sha256']==model}
    official={}
    targets=[view for view in CAMERAS]+['half_'+view for view in CAMERAS]+list(MATCH)+['low','jaw']
    for key in targets:
        if key not in records:continue
        path=ASSEMBLY/records[key]['path']
        if key in MATCH:
            view,xy=MATCH[key]
            group=exact(path,view,xy,shots[key],T)
        elif key in ('low','jaw'):
            group=boundary(path,key)
        else:
            view=key.removeprefix('half_')
            omit=('neck','neck_side') if view=='front' else ('neck','neck_base','neck_side')
            group=collect(shots,T,key,view,omit=omit)
        assert group['sha256']==records[key]['sha256']
        official[key]=group
        if 'patches' in group:
            print(key,[v['change']['delta_E76'] for v in group['patches']])
        else:
            vals=group['change_vs_ref']
            print(key,' '.join(k+'='+str(v['delta_E76']) for k,v in vals.items()))
    data=dict(model_sha256=model, shots=official, count=len(official), pending=[i for i in targets if i not in official])
    (HERE/'angles.json').write_text(json.dumps(data,indent=2,ensure_ascii=False)+'\n')

if __name__=='__main__':
    inspect()
