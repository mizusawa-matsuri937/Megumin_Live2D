"""Read-only checks on the lighting of actual Cycles PNGs. Run with python3."""
import argparse
from pathlib import Path
import json
from PIL import Image
import numpy as np

HERE = Path(__file__).resolve().parent
ASSEMBLY = HERE.parents[1]
SCHOOL = ASSEMBLY.parent
REFS = {
    "D02": SCHOOL/"stage1g/blender_d02/review/d02",
    "C26B": SCHOOL/"body01/stageC2-6b/review/color",
    "C26B_clay": SCHOOL/"body01/stageC2-6b/review/clay",
}
# Coordinates in source PNGs. Intervals are half open, starting at upper left.
PATCHES={
  'D02/front': {
    'central bangs': (471,205,580,392), 'highlight L image': (250,317,296,372),
    'highlight R image': (748,252,813,324), 'iris L image': (389,536,456,598),
    'iris R image': (642,536,709,598), 'nose light': (515,567,587,620),
    'chin': (536,760,565,801), 'side lock R image':(727,953,796,1043),
    'side lock L image':(305,953,375,1043),
  },
  'D02/face': {
    'central bangs': (443,140,591,380), 'iris L image':(291,604,404,714),
    'iris R image': (697,604,801,714), 'nose light':(502,665,585,758),
    'chin':(512,970,581,1037),
  },
  'C26B/front': {
    'neck':(546,128,565,169), 'shirt':(421,251,499,300), 'cape':(378,327,469,371),
    'rope':(336,402,391,418), 'gold':(539,328,579,367), 'coat':(449,474,469,496),
    'silver':(505,624,517,670), 'glove': (152,852,188,890), 'wrap':(403,1064,500,1085),
    'sock':(603,1052,701,1290),'boot':(429,1531,461,1671),
  },
}

def decode(a):
    try:
        return a.encode('latin1').decode('utf8')
    except UnicodeError:
        return a

def metadata(im):
    d=im.info
    return {
        "size": list(im.size), "frame": d.get("Frame"), "scene": decode(d.get("Scene","")),
        "camera": decode(d.get("Camera","")), "samples": {k:int(v) for k,v in d.items() if k.endswith('.samples')},
        "time": d.get("RenderTime"), "srgb":d.get("srgb"), "gamma": d.get("gamma"),
    }

def median(a):
    return np.round(np.median(a,axis=0),2).tolist()

def metrics(patch):
    a=patch.astype(np.float32)
    # High-frequency residuals in the central 90% include texture, edges, dithering and sampling noise.
    y=a.reshape(-1,3) @ np.array([0.2126,0.7152,0.0722],dtype=np.float32)
    Y=y.reshape(a.shape[:2])
    lap=np.abs(Y[1:-1,1:-1]-(Y[1:-1,2:]+Y[1:-1,:-2]+Y[2:,1:-1]+Y[:-2,1:-1])*.25)
    return {
        "sRGB_median": median(a.reshape(-1,3)),
        "Yprime_05_50_95": np.round(np.percentile(y,[5,50,95]),3).tolist(),
        "high_freq_residual_50_90": np.round(np.percentile(lap,[50,90]),3).tolist(),
        "255_percent_by_channel": np.round(np.mean(a==255,axis=(0,1))*100,3).tolist(),
    }

def patches(key,im):
    ref,stem=key.split('/')
    w,h=Image.open(REFS[ref]/f'{stem}.png').size
    rgb=np.asarray(im.convert('RGB'))
    if abs(w/h-im.width/im.height)>.001:
        raise ValueError('A matched view must use the reference aspect ratio.')
    result={}
    for name, box in PATCHES.get(key,{}).items():
        x0,y0,x1,y1=np.rint(np.array(box)*([im.width/w,im.height/h]*2)).astype(int)
        crop=rgb[y0:y1,x0:x1]
        if min(crop.shape[:2])>2:
            result[name]={"xyxy":[int(v) for v in (x0,y0,x1,y1)],**metrics(crop)}
    return result

def analyze(path,key):
    with Image.open(path) as im:
        report=metadata(im)
        if key in PATCHES:
            report["patches"]=patches(key,im)
        if key in ('D02/front','C26B/front','C26B_clay/front'):
            report['background']=metrics(np.asarray(im.convert('RGB'))[12:40,12:40])
        return report

def series():
    result={}
    for label,d in REFS.items():
        result[label]={path.stem:analyze(path,label+'/'+path.stem) for path in sorted(d.glob('*.png'))}
    return result

def compare(key,path):
    ref,stem=key.split('/')
    data=analyze(path,key)
    orig=analyze(REFS[ref]/f'{stem}.png',key)
    for name,region in data.get('patches',{}).items():
        old=orig['patches'][name]
        region['median_sRGB_change']=np.round(np.array(region['sRGB_median'])-np.array(old['sRGB_median']),2).tolist()
        region['Yprime_change_05_50_95']=np.round(np.array(region['Yprime_05_50_95'])-np.array(old['Yprime_05_50_95']),3).tolist()
    return {'reference': key, 'tested':path.name,'statistics':data}

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--match',choices=PATCHES)
    parser.add_argument('--path',type=Path)
    args=parser.parse_args()
    if args.match:
        if not args.path: parser.error('Specify --path to the same shot in the new assembly')
        report=compare(args.match,args.path)
    else:
        report=series()
    print(json.dumps(report, ensure_ascii=False,indent=2))
