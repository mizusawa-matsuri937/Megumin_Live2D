"""Dense face-patch diagnostics on angle-matched renders, with no image writes."""
from pathlib import Path
import json
from hashlib import sha256
import numpy as np
from PIL import Image
from sample import HERE, ASSEMBLY, PATHS, lab

# Chosen inside the upper face, eyes, cheeks and jaw in the D02 frames.
ROIS={'face':(550,715,330,285), 'front':(550,573,217,217),
      'm45':(680,585,150,195), 'p45':(420,585,150,195)}


def read(path):
    with Image.open(path) as im:
        return np.array(im.convert('RGB'))


def roi(key,rect,record):
    a_path=PATHS['D02']/(key+'.png')
    b_path=ASSEMBLY/'review'/'color'/('match_'+key+'.png')
    assert sha256(b_path.read_bytes()).hexdigest()==record['sha256']
    assert sha256(a_path.read_bytes()).hexdigest()==record['reference']['sha256']
    a,b=read(a_path),read(b_path)
    sh,sw=a.shape[:2]
    th,tw=b.shape[:2]
    cx,cy,rx,ry=rect
    yy,xx=np.mgrid[cy-ry:cy+ry+1,cx-rx:cx+rx+1]
    keep=((xx-cx)/rx)**2+((yy-cy)/ry)**2<=1.
    x,y=xx[keep],yy[keep]
    orig=a[y,x]
    # Bilinear subpixel samples in the destination PNG at exact source pixel centres.
    u,v=(x+.5)*tw/sw-.5,(y+.5)*th/sh-.5
    i,j=np.floor(u).astype(int),np.floor(v).astype(int)
    fu,fv=(u-i)[:,None],(v-j)[:,None]
    sample=(1-fv)*((1-fu)*b[j,i]+fu*b[j,i+1])+fv*((1-fu)*b[j+1,i]+fu*b[j+1,i+1])
    err=lab(sample)-lab(orig)
    d=np.linalg.norm(err,axis=1)
    return dict(ellipse_xy_rx_ry=rect,n=len(x),mean=float(np.mean(d)),
                median_p95_p99=np.percentile(d,[50,95,99]).round(3).tolist(),
                L_change_median=float(np.median(err[:,0])),
                source_all_three_at_255=int(np.count_nonzero((orig==255).all(axis=1))),
                result_all_three_at_255=int(np.count_nonzero((sample>=254.5).all(axis=1))))


if __name__=='__main__':
    data=json.loads((HERE/'angles.json').read_text())
    result={key:roi(key,area,data['shots']['match_'+key]) for key,area in ROIS.items()}
    print(result)
    result['model_sha256']=data['model_sha256']
    (HERE/'face_roi.json').write_text(json.dumps(result,indent=2)+'\n')
