"""Read C2-5b renders without modifying them. Coordinates follow the 55% renders."""
from pathlib import Path
from hashlib import sha256
from PIL import Image
import numpy as np
import argparse,json
D=Path(__file__).resolve().parent
shots={
 'skin':(759,594,dict(right_outer=(175,250),right_middle=(246,250),right_inner=(326,250),
                         left_inner=(424,250),left_middle=(503,250),left_outer=(585,250))),
 'upper':(632,533,dict(neck=(312,18),neck_lower=(312,72),tie=(329,405))),
 'legs':(504,874,dict(wrap=(169,249),stocking=(335,244),lining=(254,274),cuff=(129,449),
                       lace=(145,507,2),boot=(153,579),sole=(156,833),coat=(66,218))),
 'belt':(875,457,dict(belt=(446,230),left_pillar=(232,161),right_pillar=(636,224),front_pin=(305,214,3))),
 'overall':(489,913,dict(motif=(111,601,3),skirt=(218,371),hem=(218,406,3)))
}
def read_set(folder):
    result={}
    for stem,(w,h,coords) in shots.items():
        path=folder/(stem+'.png')
        with Image.open(path)as f:
            pixels=np.asarray(f.convert('RGB'))
        H,W=pixels.shape[:2]
        assert abs(H/h-W/w)<.01,(path,W,H)
        v={}
        for label,(x,y,*r) in coords.items():
            half=r[0] if r else 4
            x0,x1=[round(a*W/w) for a in (x-half,x+half+1)]
            y0,y1=[round(a*H/h) for a in (y-half,y+half+1)]
            med=np.median(pixels[y0:y1,x0:x1],axis=(0,1))
            v[label]={'area':[x0,y0,x1,y1],'median':'#'+bytes(np.rint(med).astype('uint8')).hex().upper()}
        result[stem]={'sha256':sha256(path.read_bytes()).hexdigest(),'dimensions':[W,H],'regions':v}
    return result
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('paths',nargs='+',type=Path)
    p.add_argument('--record',help='New local JSON file prefix, optional')
    args=p.parse_args()
    all_data={}
    for path in args.paths:
        assert path.name not in all_data
        probe=read_set(path)
        all_data[path.name]=probe
        for view,data in probe.items():
            print(path.name,view,*(n+'='+slot['median'] for n,slot in data['regions'].items()))
    if args.record:
        assert args.record.isalnum()
        out=D/(args.record+'.json')
        text=json.dumps(all_data,indent=2)+'\n'
        if out.exists(): assert out.read_text()==text,'Measurements changed'
        else:
            with out.open('x') as fp:fp.write(text)

