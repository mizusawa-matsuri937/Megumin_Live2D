"""Percentiles of unedited comparison panels. No image processing for delivery."""
from pathlib import Path
import sys
from PIL import Image
import numpy as np
here=Path(__file__).resolve().parent
root=here.parents[1]
for k in 'front inner back'.split():
    for pref in ('input/','work/fit_',*('team/07-lighting/'+s+'_' for s in sys.argv[1:])):
        path=root/(pref+k+'.png')
        if not path.exists():continue
        a=np.asarray(Image.open(path)).astype('f')
        print(k,pref)
        for lo,hi in [(80,400),(540,650),(690,755),(765,800)]:
            b=a[lo:hi];sel=b[...,0]-b[...,2]>19
            print(lo,np.round(np.percentile(b[sel],[.1,5,50,95],axis=0)).astype(int).tolist())
