"""Find which of the approved full views best matches the supplied 280x200 screen fragment."""
from pathlib import Path
from PIL import Image
import json
import sys
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2] / 'assembly02' / 'review' / 'color'


def bilinear(a, x, y):
    i, j = np.floor(x).astype(int), np.floor(y).astype(int)
    u, v = x-i, y-j
    return (a[j,i]*(1-u)+a[j,i+1]*u)*(1-v)+(a[j+1,i]*(1-u)+a[j+1,i+1]*u)*v


def loss(a, b, x, y, candidates, batch=100):
    n = len(candidates)
    diffs = np.zeros(n)
    for q in range(0,n,batch):
        u,v,k = candidates[q:q+batch].T
        i = u[:,None] + x[None,:]*k[:,None]
        j = v[:,None] + y[None,:]*k[:,None]
        err = bilinear(a,i,j)-b[y,x]
        diffs[q:q+batch] = np.mean(abs(err),axis=1)
    best = np.argmin(diffs)
    return candidates[best],float(diffs[best])


def solve(a,b):
    seed = np.array([580,455,0.64])
    for step,L,sx,sk in [(10,10,2.5,.012),(6,6,.55,.003),(4,6,.13,.00075),(2,5,.035,.00020),(1,3,.01,.00006)]:
        r = np.arange(-L,L+1)
        y,x = np.mgrid[0:b.shape[0]:step,0:b.shape[1]:step]
        candidates=seed+np.array(np.meshgrid(r*sx,r*sx,r*sk)).reshape(3,-1).T
        seed,score=loss(a,b,x.ravel(),y.ravel(),candidates)
    return dict(sRGB_MAE=score,origin=seed[:2].tolist(),source_px_per_screen_px=seed[2])


def main():
    # No copy of the submitted reference, paths or OS metadata is retained.
    b = np.asarray(Image.open(sys.argv[1]).convert('L'),float)
    assert b.shape==(200,280)
    r = {}
    for k in ['l90','l105','l120','l135','l150']:
        a=np.asarray(Image.open(ROOT/(k+'.png')).convert('L'),float)
        r[k]=solve(a,b)
        print(k,r[k],flush=True)
    (HERE/'registration.json').write_text(json.dumps(r,indent=2)+'\n')

if __name__ == '__main__':
    main()
