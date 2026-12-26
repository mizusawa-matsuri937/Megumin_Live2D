"""Compare same-camera Cycles evidence without requiring the Tripo mesh or full body.
No image writes. --complete also checks review/color against the master digest.
"""
from pathlib import Path
import argparse,json
import numpy as np
from PIL import Image
from audit import F,VIEW,REF,stats,digest,input_audit

HERE=Path(__file__).resolve().parent

def sample(path,key):
    rgb=np.asarray(Image.open(path)).astype(np.int16)
    assert rgb.shape==(1774,1132,3)
    color=rgb[:,:,0]-rgb[:,:,2]
    rows=np.arange(40,int(VIEW[key][1])-2)
    def by_threshold(t):
        mask=color>t
        if not mask.any(axis=1).reshape(887,2)[rows].all():
            raise ValueError(f"Missing geometry in {path.name} at threshold {t}")
        raw=np.c_[mask.argmax(1),1132-mask[:,::-1].argmax(1)]
        edges=raw.reshape(887,2,2).mean(axis=1)[rows]*.5
        delta=edges-REF[key+'_row'][rows]-[0,1]
        j,side=np.unravel_index(np.argmax(np.abs(delta)),delta.shape)
        return dict(row_abs_error_px=stats(delta),lower_rows_abs_error_px=stats(delta[rows>=650]),
                    max_row=int(rows[j]),max_side='right' if side else 'left')
    return {str(t):by_threshold(t) for t in [12,14,18]}

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--complete',action='store_true')
    args=ap.parse_args()
    sources=dict(raw=json.loads((F/'records/tripo.json').read_text())['sha256'])
    for label in ['fit','arc','curve']:sources[label]=digest(F/f'work/{label}L.npz')
    if args.complete:sources['color']=json.loads((F/'records/model.json').read_text())['sha256']
    ledger=[json.loads(s) for s in (F/'records/frames.jsonl').read_text().splitlines() if s]
    info=dict(reference_sha256=input_audit()['approved_sha256'],sources=sources,
              rows_start=40,rule='R-B > t',primary_threshold=14,frames={})
    for k in ['front','inner','back','sweep','dorsal','top','stride']:
        base=None;output={}
        for label,source_sha in sources.items():
            relative=f'review/{label}/{k}.png'
            p=F/relative
            sha=digest(p)
            used=next(r for r in ledger[::-1] if r['path']==relative and r['sha256']==sha)
            assert used['engine']=='CYCLES' and used['source_sha256']==source_sha
            mat=np.array(used['matrix'])
            assert np.linalg.norm(mat[:3,3])>.4
            if base is None:base=used
            assert all(used[x]==base[x] for x in ['w','h','samples','scale','threshold','adaptive_min','engine'])
            assert np.allclose(mat,np.array(base['matrix']),atol=1e-6,rtol=0)
            entry=dict(sha256=sha,mode=used['mode'])
            if k in VIEW:
                result=sample(p,k)
                entry['thresholds']=result
                print(k,label,*(result[str(t)]['row_abs_error_px']['mae'] for t in [12,14,18]))
            output[label]=entry
        info['frames'][k]=dict(entries=output,**{x:base[x] for x in ['w','h','samples','scale','engine','matrix','threshold','adaptive_min']})
    name=HERE/('matched_final.json' if args.complete else 'matched_trials.json')
    name.write_text(json.dumps(info,indent=1,allow_nan=False)+'\n')
    print(name.name,len(sources)*7,'images, 7 matched views verified')

if __name__=='__main__':
    main()
