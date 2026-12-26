"""Read the parent renderer's full-body PNG at its native size. No image writes.
Usage: python3 -B measure.py path/to/front.png [...]. Coordinates refer to the
1120 × 2000 C2-6 full-body front camera. Reduced test resolutions are scaled.
"""
from pathlib import Path
import sys, numpy as np
from PIL import Image

def measure(p):
    with Image.open(p) as im:img=np.asarray(im.convert('RGB'))
    h,w=img.shape[:2]
    assert abs(w/h-.56)<.002
    def at(x,y):
        i,j=round(x*w/1120),round(y*h/2000)
        c=np.median(img[j-1:j+2,i-1:i+2],axis=(0,1))
        return '#%02X%02X%02X'%tuple(c.astype(int))
    def samples(title,xy):
        print(title,' '.join(f'{x},{y}={at(x,y)}'for x,y in xy))
    print(p.parent.name,p.name,w,h)
    samples('neck',[(559,144),(573,144),(580,144),(587,144)])
    samples('hand R/L',[(139,944),(983,944)])
    samples('thigh R/L',[(452,968),(653,968)])
    samples('above wrap',[(459,1038)])
    # Read the 50% boundary of the light strip from the vertical profile.
    # The garment and skin have different R−B values even when both are bright.
    x=round(457*w/1120)
    r,g,b=np.median(img[:,x-1:x+2],axis=1).T
    y=np.arange(h)*2000/h
    first=lambda ok:int(np.flatnonzero(ok)[0])
    top=first((y>900)&(r>190)&(g>140))
    edge=first((y>998)&(g>206))
    end=first((y>1020)&(g>218)&(r-b<15))
    print('Right exposed skin, light onset, textile',top,edge,end,
          'band fraction %.3f'%((end-edge)/(end-top)))

if __name__=='__main__':
    if len(sys.argv)<2:raise SystemExit(__doc__)
    for name in sys.argv[1:]:measure(Path(name))

