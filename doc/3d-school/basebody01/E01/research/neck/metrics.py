"""Measure narrow-strip luminance variation on the isolated 12-sample clay pair."""
from pathlib import Path
import hashlib,json,numpy as np
from PIL import Image
here=Path(__file__).resolve().parent
report=dict(test='Left orthographic view. 1500 x 600, scale 0.060 BU, center Z 0.936, CPU Cycles 12 samples. No denoiser.',
        method='Rec.709-weighted sRGB [0,255]. Average columns [230,1230) in 50 blocks of 20 px. For each block take the largest absolute difference of rows y+2 and y-2, y in [215,260). Report median, 95th percentile and maximum over the 50 blocks.')
for name in ('clay','clay_tangent'):
    p=here/(name+'.png')
    color=np.asarray(Image.open(p).convert('RGB'))
    assert color.shape==(600,1500,3)
    y=color@np.array([.2126,.7152,.0722])
    band=y[:,230:1230].reshape(len(y),50,20).mean(2)
    d=np.abs(band[217:262]-band[213:258]).max(0)
    report[name]=dict(sha256=hashlib.sha256(p.read_bytes()).hexdigest(),
                      four_row_delta_median_P95_max=np.percentile(d,[50,95,100]).tolist())
(here/'metrics.json').write_text(json.dumps(report,indent=2)+'\n')
