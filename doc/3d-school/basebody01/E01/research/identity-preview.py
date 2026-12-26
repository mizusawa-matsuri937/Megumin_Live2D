"""Recheck first-pass candidate renders in work/views. No image or model is modified."""
from pathlib import Path
import hashlib,json,sys
from PIL import Image
from collections import deque
import numpy as np
D=Path(__file__).resolve().parent
E=D.parent
A=E.parents[1]/"assembly03"
images=E/"work/views"
shots={s["id"]:s for s in json.loads((A/"records/shots.json").read_text())}
def rgb(p):
    with Image.open(p) as im:return np.asarray(im.convert("RGB"),np.int16)
def intervals(row):
    mask=np.max(np.abs(row-row[0]),axis=1)>16
    d=np.diff(np.r_[0,mask,0])
    return [(int(lo),int(hi)) for lo,hi in zip(np.where(d>0)[0],np.where(d<0)[0]) if hi-lo>=3]
def edges(a):
    h,w=a.shape[:2]; fac=2560/h
    slab=a[:int(490/fac),int(440/fac):int(1000/fac)]
    mask=np.max(abs(slab-slab[:,:1]),axis=2)>16
    H,W=mask.shape
    seen=np.zeros_like(mask)
    q=deque([(0,0)])
    while q:
        y,x=q.pop()
        if seen[y,x] or mask[y,x]:continue
        seen[y,x]=True
        if x>0:q.append((y,x-1))
        if y>0:q.append((y-1,x))
        if x+1<W:q.append((y,x+1))
        if y+1<H:q.append((y+1,x))
    img=np.pad(~seen,1)
    more=img[1:-1,:-2]&img[1:-1,2:]&img[:-2,1:-1]&img[2:,1:-1]
    y,x=np.where(mask&~more)
    return np.array([fac*(y+.5),440+fac*(x+.5)]).T
def contour(a,b):
    aa,bb=map(edges,(a,b))
    d=[];bad=[]
    for p,q in ((aa,bb),(bb,aa)):
        p=p[(p[:,0]<480)]
        for i in range(0,len(p),64):
            points=p[i:i+64]
            dist=np.sqrt(np.square(points[:,None,:]-q[None,:,:]).sum(axis=2).min(axis=1))
            d.extend(dist)
            bad.extend(points[dist>4])
    return dict(samples=len(d),p95_px=float(np.percentile(d,95)),max_px=float(np.max(d)),
        count_gt4_px=len(bad),bbox_yx_gt4_px=[np.min(bad,axis=0).tolist(),np.max(bad,axis=0).tolist()] if bad else None)
def head(a,ref):
    # Match the centre of each half-size sample to two adjacent 1:1 rows.
    delta=[]
    for y in range(45,246):
        L,R=intervals(a[y]),[intervals(ref[j]) for j in (2*y,2*y+1)]
        assert L and all(R)
        delta.append([2*L[0][0]-.5*sum(x[0][0] for x in R),2*L[-1][1]-.5*sum(x[-1][1] for x in R)])
    d=np.abs(np.asarray(delta))
    return dict(rows=[45,245],samples=int(d.size),mean_abs_px=float(d.mean()),p95_abs_px=float(np.percentile(d,95)),max_abs_px=float(d.max()),count_gt4_px=int((d>4).sum()))
def sample(a,s):
    fac=a.shape[0]/s["scale"]
    vals=[]
    for z in [.910,.9095,.905,.900,.890,.880,.850,.8,.780,.760,.750,.74,.73,.72,.70,.68,.67,.66,.65,.64,.63,.62,.61,.60,.59,.58,.57,.56,.55,.54,.53,.52,.51,.50,.48,.45,.40,.38,.36,.35,.30,.28,.25,.20,.15,.10,.08,.06,.04,.025,.02]:
        y=int(a.shape[0]*.5+(s["m"][2][-1]-z)*fac)
        ix=intervals(a[y]);bounds=[ix[0][0],ix[-1][1]]
        vals.append(dict(z_nominal_BU=z,row=y,outer_span_BU=(bounds[1]-bounds[0])/fac,spans=[dict(x_px=[i,j],width_BU=(j-i)/fac,mid_px=(i+j)/2) for i,j in ix]))
    return vals
result=dict(stage="First K/S previews at half-size A03 cameras. Intervals are projections including garments. Head extents exclude long side locks.",sha256={},checks={})
for mode in ["K","S"]:
    r={}
    names=["front","back","l90"] + (["neckL","half_front","handL","wrist","l45"] if mode=="K" else [])
    for name in names:
        f=images/(mode+"_"+name+".png")
        result["sha256"][f.name]=hashlib.sha256(f.read_bytes()).hexdigest()
        if name not in ("front","back","l90"):continue
        a=rgb(f)
        assert a.shape==(1280,720,3)
        ref=rgb(A/"review/color"/(name+".png"))
        assert ref.shape==(2560,1440,3)
        r[name]=dict(head=head(a,ref),contour=contour(a,ref),sections=sample(a,shots[name]))
        if name=="l90":
            control=ref.reshape(1280,2,720,2,3).mean((1,3))
            r[name]["A03_half_sampling_control"]=contour(control,ref)
            r[name]["A03_half_sampling_vs_candidate"]=contour(control,a)
        if name=="front":
            X=a[400:505,330:380]
            r[name]["shirt"]={"ROI":"x[330,380) y[400,505)","pixels":int(X.shape[0]*X.shape[1]),"white_rgb255":int(np.all(X==255,axis=-1).sum()),"min_rgb":X.min((0,1)).tolist(),"max_rgb":X.max((0,1)).tolist()}
        print(mode,name,r[name]["contour"],r[name].get("shirt",""))
    result["checks"][mode]=r
path=D/"identity-preview.json"
if "--second" in sys.argv:
    path=D/"identity-preview-2.json"
    result["stage"]="Second K/S previews. Updated shirt lighting, sleeve and forearm transition. Half size only."
    a=rgb(images/"K_wrist.png")
    y=a@np.array([.2126,.7152,.0722])
    wrist=[]
    for col in range(385,560,15):
        profile=y[427:492,col:col+12].mean(axis=1)
        delta=profile[2:]-profile[:-2]
        i=int(np.argmax(abs(delta)))
        wrist.append(dict(x=[col,col+12],row=i+428,delta_2rows=float(delta[i])))
    result["K_wrist_12px_mean_luma_sRGB"]=wrist
if path.exists() and json.loads(path.read_text())["sha256"]!=result["sha256"]:
    raise SystemExit("working previews changed, keeping the earlier record")
path.write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False)+"\n")
