"""Read-only visual audit of approved Cycles images and optional A03 rematches.
From this directory: python3 -B sample.py [A02|A03]. No image files are written.
"""
from pathlib import Path
from hashlib import sha256
import json
import sys
import numpy as np
from PIL import Image

HERE=Path(__file__).resolve().parent
SCHOOL=HERE.parents[2]
# Pixel centers, top-left origin, x right, y down, independent of avatar handedness.
SAMPLES = {
 'l120':[(673,526),(692,526),(684,542),(721,543)],
 'half_l135':[(693,785),(693,816)],
 'half_l90':[(764,779),(764,810),(690,1090),(768,1087),(832,1090),(763,1152)],
 'rearL':[(893,870),(900,995),(1085,856),(1140,962)],
 'rearR':[(642,870),(635,995)],
 'neckL':[(830,909),(830,1030)],
 'jawL':[(925,741),(925,814)],
 'napeL':[(627,668),(686,683),(698,729)],
 'neckline':[(1007,524),(1038,565),(1007,612),(1061,615)],
 'head_l45':[(476,1396),(842,1097),(829,1140)],
 'locksL':[(960,1060),(1160,1083),(1270,1103),(1195,1235)],
 'locksR':[(893,937),(898,937),(912,937)],
 'braid':[(888,541),(931,544),(888,604),(895,748)],
 'claspR':[(497,42),(510,42)],
 'face':[(673,770),(390,927),(1035,926)],
 'jaw':[(721,680),(721,762),(721,857)],
 'tie':[(674,464),(675,740),(706,885),(707,994)],
 'under':[(648,691),(681,652),(694,912),(696,928)],
}
XBOX={90:(712,742),105:(680,728),120:(663,707),135:(655,696),150:(652,685)}
def rect(ang,side):
    a,b=XBOX[ang]
    if side=='r':
        a,b=1440-b,1440-a
    return (a,517,b,538)

def get(p):
    arr=np.asarray(Image.open(p).convert('RGB'),dtype=np.int16)
    return arr,sha256(p.read_bytes()).hexdigest()

def samples(a,xy):
    x,y=xy
    v=a[y-2:y+3,x-2:x+3]
    assert v.shape==(5,5,3)
    return np.median(v,axis=(0,1)).astype(int).tolist()

def spot(arr,bounds):
    x0,y0,x1,y1=bounds
    area=arr[y0:y1,x0:x1]
    r,g,b=area.transpose(2,0,1)
    m=(r>=145)&(r<=185)&(b-g>=9)&(b-g<=24)&(r-b>=20)&(r-b<=38)
    return dict(region_xyxy=list(bounds),area_px=int(m.size),dark_mauve_px=int(m.sum()),
                median_sRGB=np.median(area.reshape(-1,3),axis=0).tolist(),
                p05_sRGB=np.percentile(area.reshape(-1,3),5,axis=0).tolist())

def main():
    title=sys.argv[1] if len(sys.argv)>1 else 'A02'
    assert title in ['A02','A03']
    source=SCHOOL/('assembly'+title[-2:])/'review'
    r={'label':title,'description':'Fixed sRGB 5x5 medians in actual PNG. All x,y from top-left. Region uses half-open bounds. Dark mauve mask characterizes A02 patch color only, not all shadows.','paired':{},'samples':{},'sha256':{}}
    for side in ['l','r']:
        for ang in XBOX:
            name=side+str(ang)
            arr,h=get(source/'color'/(name+'.png'))
            assert arr.shape==(2560,1440,3)
            r['sha256']['color/'+name]=h
            r['paired'][name]=spot(arr,rect(ang,side))
    for name,points in SAMPLES.items():
        r['samples'][name]=data=[dict(xy=list(t)) for t in points]
        for mode in ['color','clay']:
            arr,h=get(source/mode/(name+'.png'))
            r['sha256'][mode+'/'+name]=h
            for dst,pt in zip(data,points):
                dst[mode]=samples(arr,pt)
    if title=='A02':
        r['historical']={}
        body=SCHOOL/'body01/stageC2-6b/review/color'
        head=SCHOOL/'stage1g/blender_d02/review/d02'
        for src,shots in [
            (body,{'l90':[(488,168),(490,182),(493,340),(448,340)],'l135':[(474,169),(496,184)],'r90':[(655,168),(655,182)]}),
            (head,{'m90':[(687,1185)],'m45':[(508,1181)],'p45':[(335,1139)]})]:
            for name,points in shots.items():
                key=('/'.join([('C26B' if src==body else 'D02'),name]))
                arr,h=get(src/(name+'.png'))
                r['sha256'][key]=h
                r['historical'][key]=[dict(xy=list(t),color=samples(arr,t)) for t in points]
    p=HERE/(title.lower()+'.json')
    p.write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n')
    print(p.name,{n:d['dark_mauve_px'] for n,d in r['paired'].items()})
if __name__=='__main__':
    main()
