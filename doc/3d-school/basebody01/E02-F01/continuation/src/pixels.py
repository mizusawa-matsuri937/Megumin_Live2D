"""R2 only. Measure registered native PNGs and compare the unchanged portion to both past versions."""
import json,hashlib
from pathlib import Path
from collections import Counter
from PIL import Image
import numpy as np
C=Path(__file__).resolve().parents[1]
R=C.parent
def rgb(p):
    with Image.open(p) as im:
        assert im.mode=='RGB'
        return np.asarray(im)
def edge(a):
    y,x=np.nonzero((abs(a[:1800].astype('i2')-np.array([222,226,234],dtype='i2')).max(2)>16))
    ranges=np.zeros((1800,2),int);ranges[:,0]=1440
    np.minimum.at(ranges[:,0],y,x);np.maximum.at(ranges[:,1],y,x)
    return ranges
def compare(a,b):
    x,y=edge(a),edge(b); common=(x[:,0]<1440)&(y[:,0]<1440)
    err=abs(x[common]-y[common])
    span=lambda e:int((e[:480,1]-e[:480,0]+1).max())
    assert common.sum()>1500
    return dict(max=int(err.max()),p95=float(np.percentile(err,95)),common_rows=int(common.sum()),
                head_hair_span=[span(x),span(y)],rgb_mean=float(abs(a[:1800].astype(float)-b[:1800]).mean()))
def main():
    rows={r['path']:r for r in map(json.loads,(C/'records/frames.jsonl').read_text().splitlines())}
    assert len(rows)==118
    stats={};pairs={};summary=Counter()
    for name,record in rows.items():
        p=C/name
        assert record['engine']=='CYCLES' and record['device']=='GPU'
        assert hashlib.sha256(p.read_bytes()).hexdigest()==record['sha256']
        a=rgb(p);assert a.shape==(record['h'],record['w'],3)
        mode=p.parent.name;summary[mode]+=1
        stats[name]=dict(min=int(a.min()),max=int(a.max()),black=int((a.max(2)==0).sum()))
        assert np.ptp(a)>28
        if mode=='color' and p.stem.startswith(('bare_','shoe_')):
            pairs[p.stem]={k:compare(a,rgb(R/'review'/v/p.name)) for k,v in [('R1','color'),('E02','e02')]}
    assert len(pairs)==12
    report=dict(total=len(rows),counts=summary,black=sum(x['black']for x in stats.values()),frames=stats,identity=pairs,
                scope='全身图上方 1800 行。前景与 E02 统一背景任意通道差大于 16，比较共同行左右外缘。头发宽度取前 480 行。')
    (C/'qa/pixels.json').write_text(json.dumps(report,ensure_ascii=False,indent=1)+'\n')
    print(summary,report['black'])
    for k in ['R1','E02']:print(k,'max',max(a[k]['max']for a in pairs.values()),'p95',max(a[k]['p95']for a in pairs.values()),'front',pairs['bare_front'][k])
if __name__=='__main__':main()
