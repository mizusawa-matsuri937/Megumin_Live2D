"""Check external contours independently of horizontal span changes across disconnected objects."""
import json,runpy
from pathlib import Path
import numpy as np
P=Path(__file__).resolve().parents[1];I=P.parent/'E02-integrated'
tool=runpy.run_path(str(I/'team/06/silhouette.py'))
frames=json.loads((P/'qa/whole-images.json').read_text())['frames']
out={}
def measure(d,v):
 return dict(n=int(len(d)),max=float(np.max(d)),peak_yx=v[d.argmax()].tolist(),over4=int((d>4).sum()),p95=float(np.percentile(d,95)))
for name in frames:
 rel='review/'+name.replace('_','/')+'.png'
 a=tool['decode'](P/rel)[0]['full'];b=tool['decode'](I/rel)[0]['full']
 d=np.r_[tool['nearest'](a,b),tool['nearest'](b,a)]
 v=np.vstack([a,b]);z=.578+(1280-v[:,0]-.5)*(1.227/2560.)
 inside=(z>.925)&(z<.951)
 out[name]=dict(neck=measure(d[inside],v[inside]),other=measure(d[~inside],v[~inside]))
for zone in ['neck','other']:
 print(zone,max(row[zone]['max'] for row in out.values()),max(row[zone]['p95']for row in out.values()),
       [(k,u[zone]['peak_yx'])for k,u in out.items()if u[zone]['over4']][:10])
(P/'qa/silhouette.json').write_text(json.dumps(dict(frames=out,method='24 角 × 2 穿着。双方全部可见外轮廓像素到另一版最近外轮廓像素的双向欧氏距离，分区依据像素中心世界高度 Z 0.925–0.951。'),ensure_ascii=False,indent=1)+'\n')
