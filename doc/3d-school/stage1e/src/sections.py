"""World space plane cuts through the evaluated head, plus a rerun of the 1D frontal iris test."""
import json,math,tempfile
from pathlib import Path
import numpy as np
from PIL import Image
from studio import D, R, read, draw, png
from measure import read_head, sagittal, cut

def red(n):
    # Same crop and palette as stage1/src/shots.json and metrics.py.
    with tempfile.TemporaryDirectory() as folder:
        f=Path(folder)
        tri=np.vstack([a for key,(part,a) in read(n).items() if part in ('hair','face')])
        tri.tofile(f/'hair.tri')
        image=draw(f/'hair.tri',1250,0,0,1358,350,2,2,f/'rgb').reshape(1250,1250,4)
    if n=='base':
        assert np.array_equal(image,np.asarray(Image.open(D.parent/'stage1/proof/study/rgb_0.png').convert('RGBA')))
    png(D/('review/eyes_'+n+'.png'),image.tobytes(),1250,1250)
    r,g,b,alpha=image.astype('i2').transpose(2,0,1)
    y,x=np.ogrid[0:1250,0:1250]
    x=(x+.5-625)*.28
    z=1358-(y+.5-625)*.28
    ok=(alpha>245)&(r>g+45)&(r>b+30)&(g<125)
    rec={}
    for key,lo,hi,bot,top in [('eye',26,63,1310,1348),('inc_lashes',21,68,1308,1349),('below_lashes',23,66,1308,1343)]:
        centers=[]
        for sign in (-1,1):
            j,i=np.nonzero(ok&(sign*x>=lo)&(sign*x<=hi)&(z>bot)&(z<top))
            centers.append([float(x[0,i].mean()),float(z[j,0].mean())])
        h=(centers[0][1]+centers[1][1])/2.
        rec[key]=dict(centers=centers,ipd=centers[1][0]-centers[0][0],height=h,eye_to_mouth_fraction=(h-1270)/(h-1237))
    return rec

def section(n):
    tri,_,source=read_head(R/n)
    v,i=np.unique(tri.reshape(-1,3),axis=0,return_inverse=True)
    f=i.reshape(-1,3)
    ring=np.array([[0,1],[1,2],[2,0]])
    out={'source':source,'red':red(n),'horizontal':{},'oblique':{}}
    for z in [1241,1252,1258,1266,1273,1282,1296,1304]:
        segments=[]
        for t in tri[(tri[:,:,2].min(1)<=z)&(tri[:,:,2].max(1)>=z)]:
            a=cut(t,ring,t[:,2],z)
            if len(a)==2:
                segments.append(np.column_stack([a[:,0],-a[:,1]]).round(4).tolist())
        out['horizontal'][z]=segments
    for deg in [0,20,35,45,55]:
        c=math.cos(math.radians(deg));s=math.sin(math.radians(deg))
        # x' = c*x - s*F, F' = s*x+c*F. x'=0 is the oblique vertical plane.
        p=v@np.array([[c,-s,0],[s,c,0],[0,0,1.]])
        lines=sagittal(p,f,0,1270)
        out['oblique'][deg]=np.round(lines,4).tolist()
    return out

if __name__=='__main__':
    data={'method':'Millimetres. Independent horizontal line segments [[X, F=-Y], [X,F]] at world Z, including the oral cavity. Oblique rows [Z, radial front, radial back], along ray (sin(a),-cos(a),0) at each height. Front may enter oral opening. Red = earlier 1250 px thresholds, 0.28 mm/px, no line art.'}
    for n in ['base','final']:
        data[n]=section(n)
        print(n,data[n]['red']['eye'],[(a,data[n]['oblique'][a][0]) for a in data[n]['oblique']])
    (D/'review/sections.json').write_text(json.dumps(data,ensure_ascii=False,separators=(',',':'))+'\n')
