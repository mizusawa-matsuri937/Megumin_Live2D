"""Read paired Cycles pixel medians (no changes to image files)."""
from pathlib import Path
from PIL import Image
import numpy as np
import json
D=Path(__file__).resolve().parents[1]
out={}
for part,k,x,y in [('neck','front',430,111),('hand_R_mid','handR',364,622),('hand_L_mid','handL',512,596),('leg_R','front',358,744),('leg_L','front',498,738),('brooch','chest',580,418)]:
 record={'view':k,'center':[x,y]}
 for tag,p in [('original',D.parent/'stageC/review/C01'/f'{k}.png'),('d02light',D/'render'/f'{k}_d02light.png')]:
  rgb=np.asarray(Image.open(p))[y-9:y+10,x-9:x+10,:3]
  assert rgb.shape==(19,19,3)
  record[tag]=np.median(rgb.reshape(-1,3),axis=0).tolist()
 out[part]=record
out['D02_chin']={'view':'front','center':[550,773],'d02light':np.median(np.asarray(Image.open(D.parents[1]/'stage1g/blender_d02/review/d02/front.png'))[764:783,541:560,:3].reshape(-1,3),axis=0).tolist()}
(D/'records/srgb.json').write_text(json.dumps(out,indent=2)+'\n')
for k,v in out.items():print(k,v.get('original'),v['d02light'])
