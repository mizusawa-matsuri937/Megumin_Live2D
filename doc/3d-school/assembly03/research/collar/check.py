"""Inspect exact same physical regions of the 120° Cycles renders at all pixel densities.

Run python3 -B check.py. This writes only report.json next to this file.
Use --require-final for a final package, or run without A03 for a baseline.
"""
import argparse,hashlib,json
from pathlib import Path
from PIL import Image
import numpy as np
Q=Path(__file__).resolve().parent
A=Q.parents[1]
# Coordinates in the 1960 x 1400 source grid, half-open, image origin top-left.
REGIONS={
 'main_band': (1005,666,1235,687),
 'front_tongue':(960,738,1018,780),
 'rear_tongue':(1170,722,1204,780),
 'front_reference':(960,921,1018,965),
 'rear_reference':(1170,921,1204,965),
 'side_reference':(1460,700,1555,792),
 'seam_above':(1130,1058,1232,1075),
 'seam_dark':(1130,1108,1232,1123),
 'seam_below':(1130,1190,1232,1220),
 'skin':(950,450,1140,543),
 'hair':(490,360,676,631),
 'shirt':(1370,1220,1516,1340),
 'underside':(737,1116,761,1135)
}
def lum(rgb):
 return rgb[...,0]*.2126+rgb[...,1]*.7152+rgb[...,2]*.0722
def record(p):
 with Image.open(p) as im:
  assert im.width*5==im.height*7, 'Expected a 7:5 orthographic crop'
  a=np.array(im.convert('RGB'));w,h=im.size
  tags={k:im.info.get(k) for k in ('Camera','Scene','Frame')}
  for k,t in tags.items():
   if t:
    try:tags[k]=t.encode('latin1').decode()
    except UnicodeError:pass
  # Browser and file privileges do not require workstation paths in this record.
  if 'File' in im.info: tags['File']=Path(im.info['File']).name
 scale=w/1960
 out={}
 for name,box in REGIONS.items():
  x,y,u,v=np.rint(np.array(box)*scale).astype(int)
  arr=a[y:v,x:u]; l=lum(arr)
  out[name]={'rgb_median':np.median(arr,axis=(0,1)).tolist(),
             'luma_median':round(float(np.median(l)),4),
             'luma_p05':round(float(np.percentile(l,5)),4),
             'luma_p95':round(float(np.percentile(l,95)),4),'pixel_count':int(l.size)}
 m={k:v['luma_median']for k,v in out.items()}
 delta={'main_band':(m['front_reference']+m['rear_reference'])/2-m['main_band'],
        'front_tongue':m['front_reference']-m['front_tongue'],
        'rear_tongue':m['rear_reference']-m['rear_tongue'],
        'side_to_band':m['side_reference']-m['main_band'],
        'seam_to_shirt':m['seam_below']-m['seam_dark'],
        'seam_to_upper':m['seam_above']-m['seam_dark']}
 # The lowest 5th percentile of each target area also reveals small residuals.
 x,y,u,v=np.rint(np.array([936,660,1270,810])*scale).astype(int)
 l=lum(a[y:v,x:u])
 return {'image':str(p.relative_to(A)), 'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),
         'width':w, 'height':h, 'tags':tags, 'regions':out,
         'luma_deltas':{k:round(v,4)for k,v in delta.items()},
         'affected_patch_luma_p05_p50_p95':[round(float(v),3)for v in np.percentile(l,[5,50,95])]}
def main():
 ap=argparse.ArgumentParser()
 ap.add_argument('--require-final',action='store_true')
 args=ap.parse_args()
 sources={s:A/('research/'+s+'/collar120.png') for s in ['baseline','trial1','trial2']}
 sources['final']=A/'art/collar120.png'
 report=dict(reference_grid=[1960,1400], source_rectangles=REGIONS,
  method='Median of per-pixel sRGB luma Y prime = 0.2126 R + 0.7152 G + 0.0722 B, range 0–255. Pixel coordinates scale uniformly with image width. Luma differences are signed values between target and adjacent cloth. No exposure normalization. No change to any render.',
  results={})
 for s,p in sources.items():
  if not p.is_file():
   if s=='baseline' or s=='final' and args.require_final:raise FileNotFoundError(p)
   continue
  r=report['results'][s]=record(p)
  base=report['results']['baseline']
  camera=json.loads((A/'records/original120.json').read_text())
  if s!='final':
   shot=camera if s=='baseline' else json.loads((A/'records'/(s+'.json')).read_text())['closeup']
   assert r['sha256']==shot['sha256']
   assert r['tags']['Camera']==shot['camera'] and (r['width'],r['height'])==(shot['width'],shot['height'])
   assert abs(camera['scale']-shot['scale'])<1.e-8 and np.allclose(shot['matrix'],camera['matrix'],atol=1.e-7,rtol=0)
   r['same_orthographic_camera_as_baseline']=True
  controls=['skin','hair','shirt','seam_dark','seam_above','seam_below','underside']
  r['control_luma_change']={k:round(r['regions'][k]['luma_median']-base['regions'][k]['luma_median'],4) for k in controls}
  print(s,r['luma_deltas'],r['affected_patch_luma_p05_p50_p95'],r['control_luma_change'])
 (Q/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
if __name__=='__main__':main()
