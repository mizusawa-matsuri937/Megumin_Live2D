"""Independent audit of the two real Cycles drape candidates."""
import numpy as np, hashlib,json
from pathlib import Path
from PIL import Image
Q=Path(__file__).resolve().parent;A=Q.parents[1]
shots=['front','half_front','half_l90','half_r90','half_l45','locks','locksL','locksR','low','rearL']
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def check(name,metrics):
 d=json.loads((A/'research/physics'/metrics).read_text());result={}
 for s in ('R','L'):
  q=d['sides'][s];x,y,z=q['lowest_tip']
  result[s]={'tip_below_chin_H':q['tip_below_chin_H'],'clasp_lateral_H':abs(y)/.205,'clasp_vertical_below_H':(.8428-z)/.205,'peak_turn_deg':q['peak_turn_deg'],'contact_measures':q['min_by_nearest_group_BU']}
 result['patch_sha256']=d['patch_sha256']
 result['frames']={}
 for shot in shots:
  p=A/'research'/name/(shot+'.png')
  with Image.open(p) as im:
   im.load()
   output={'sha256':sha(p),'dimensions':im.size,'samples':int(im.info['cycles.ViewLayer.samples'])}
   if shot.startswith('half_'):
    x,y,z=np.array(im)[:,:,:3].transpose(2,0,1).astype(float)
    mask=(x<150)&(y<125)&(z<130)&(x>y)&(x>z-3)
    runs={}
    for level in [.925,.9,.88,.86,.845,.84]:
     j=int(round(480+960*(.905-level)/.556-.5))
     i=np.flatnonzero(mask[j])
     s=np.split(i,np.flatnonzero(np.diff(i)>2)+1) if len(i) else []
     runs[str(level)]={'row':j,'segments_x':[[int(u.min()),int(u.max())] for u in s if len(u)>4]}
    output['chestnut_coloured_regions']=runs
   result['frames'][shot]=output
 return result
def main():
 x=check('elastic','drape_alternative.json');y=check('elastic3d','final.json')
 for k in shots:
  q=x['frames'][k];r=y['frames'][k]
  assert q['dimensions']==r['dimensions'] and q['samples']==r['samples']==14
  assert q['sha256']!=r['sha256']
 (Q/'drape_comparison.json').write_text(json.dumps({'elastic':x,'elastic3d':y},indent=1)+'\n')
if __name__=='__main__':main()
