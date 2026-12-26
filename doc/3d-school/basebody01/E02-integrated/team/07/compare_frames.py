"""Compare only matching pre-rendered orthographic panels. Never resample any image."""
import json

from audit import HERE,I,R,E,R2,read,sources
import numpy as np
from PIL import Image

def diff(left,right,x,y,x2,y2):
    a=left[y:y2,x:x2].astype(np.int16)
    b=right[y:y2,x:x2].astype(np.int16)
    warm=(a[:,:,0]-a[:,:,2]>14)|(b[:,:,0]-b[:,:,2]>14)
    d=abs(a-b)
    assert warm.any()
    return dict(box_xyxy=[x,y,x2,y2],warm_pixels=int(warm.sum()),
                mean_rgb_abs=float(d.mean()),max_rgb_abs=int(d.max()),
                warm_mean_rgb_abs=float(d[warm].mean()),warm_p95=float(np.percentile(d[warm],95)))

def verify(groups):
    ref=read(HERE/'baseline.json')
    build=read(I/'records/build.json')
    model=read(I/'records/model.json')
    assert ref['models']['R2']==build['input']==R2
    assert build['surface']==ref['poses']['Basis']['body_R2']
    orig=read(E/'records/joints.json')['joints']
    current=read(I/'records/joints.json')['joints']
    assert set(current)==set(orig)
    changes=sorted(k for k in current if current[k]!=orig[k])
    assert changes==sorted(f'{k}.{s}' for k in ('heel','ball','toe1.tip') for s in 'LR')
    assert sorted(build['proxy_edits'])==sorted(f'{k}.{s}' for k in ('shin','foot') for s in 'LR')
    src=read(R/'records/frames.jsonl')
    # The project adds unrelated views to its ledger. Validate individual selected records.
    ledger=I/'records/frames.jsonl'
    rows={q['path']:q for q in map(json.loads,ledger.read_text().splitlines())}
    views={}
    for layer in groups:
        for k,windows in ref['registered_hand_windows'].items():
            before=f'review/color/{layer}_{k}.png'
            after=f'review/{layer}/{k}.png'
            a,b=src[before],rows[after]
            assert a['sha256']==read(R/before) and b['sha256']==read(I/after)
            assert a['source_sha256']==R2 and b['source_sha256']==model['sha256']
            assert a['engine']==b['engine']=='CYCLES'
            assert a['mode']==layer and b['mode']==list(build['views'])[0 if layer=='bare' else 1]
            for field in ('matrix','camera','scale','w','h','samples'):
                assert a[field]==b[field]
            with Image.open(R/before) as im: old=np.asarray(im)[:,:,:3]
            with Image.open(I/after) as im: new=np.asarray(im)[:,:,:3]
            assert old.shape==new.shape==(b['h'],b['w'],3)
            views[after]={s:diff(old,new,*w['box_xyxy']) for s,w in windows.items()}
    result=dict(source=R2,model_record=model,changed_joints=changes,proxy_edits=sorted(build['proxy_edits']),
                registered_windows=views,files=sources)
    print('Frames',len(views),'areas',2*len(views))
    for k in ('mean_rgb_abs','max_rgb_abs','warm_mean_rgb_abs','warm_p95'):
        q=[a[k] for r in views.values() for a in r.values()]
        print(k,min(q),max(q))
    return result

if __name__=='__main__':
    out=verify(['bare','shoe'])
    (HERE/'frames.json').write_text(json.dumps(out,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
