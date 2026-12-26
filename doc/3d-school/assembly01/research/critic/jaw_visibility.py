"""Reproject exported C26B parts and D02, without editing model or render files.

Only inspect D02 skin/hair and the final neck in the selected image windows.
Projection of the two separate C26B tie components is measured independently.
All camera coordinates use the top left origin and pixel centre sampling.
"""
from pathlib import Path
import json
import numpy as np
from PIL import Image
BASE = Path(__file__).resolve().parents[2]
shots = {d["id"]:d for d in json.load(open(BASE/"records/shots.json"))}
data = lambda n: np.load(BASE/"work"/(n+".npz"))
def to_pixel(v,camera):
    m=np.linalg.inv(camera["m"])
    p=v@m[:3,:3].T+m[:3,3]
    p[:,:2]*= np.array([1,-1])*max(camera["w"],camera["h"])/camera["scale"]
    p[:,:2]+=np.array([camera["w"],camera["h"]])/2
    return p
def silhouette(v,f,kind,cam,xs,interval):
    """Return nearest camera-space Z and surface classes along the selected columns."""
    m=to_pixel(v,cam)
    t=m[f]
    lo=t[:,:,:2].min(1)
    hi=t[:,:,:2].max(1)
    keep=(lo[:,0]<max(xs)+1)&(hi[:,0]>min(xs))&(lo[:,1]<interval[1])&(hi[:,1]>interval[0])
    f,kind,lo,hi=f[keep],kind[keep],lo[keep],hi[keep]
    y=np.arange(*interval)+.5
    fullz=np.full((len(xs),len(y)),-1e3)
    ids=np.zeros_like(fullz,dtype=int)
    for col,x in enumerate(np.asarray(xs)+.5):
        hit=np.flatnonzero((lo[:,0]<=x)&(hi[:,0]>=x))
        a,b,c=m[f[hit]].transpose(1,0,2)
        u,v=b-a,c-a
        det=u[:,0]*v[:,1]-u[:,1]*v[:,0]
        with np.errstate(divide="ignore",invalid="ignore"):
            s=((x-a[:,0])*v[:,1]-(y[:,None]-a[:,1])*v[:,0])/det
            w=((y[:,None]-a[:,1])*u[:,0]-(x-a[:,0])*u[:,1])/det
        iy,it=np.nonzero((s>=0)&(w>=0)&(s+w<=1))
        z=a[it,2]+s[iy,it]*u[it,2]+w[iy,it]*v[it,2]
        np.maximum.at(fullz[col],iy,z)
        pick=fullz[col,iy]==z
        ids[col,iy[pick]]=kind[hit[it[pick]]]
    return fullz,ids
def to_lab(rgb):
    t=rgb/255
    t=np.where(t>0.04045,((t+0.055)/1.055)**2.4,t/12.92)
    t=(np.array([[.4124564,.3575761,.1804375],[.2126729,.7151522,.0721750],[.0193339,.119192,.9503041]])@t)/np.array([.95047,1.,1.08883])
    t=np.where(t>0.00885645,np.cbrt(t),t*7.787+16/116)
    return np.array([116*t[1]-16,500*(t[0]-t[1]),200*(t[1]-t[2])])
def seam():
    d=data("head")
    a=np.array(json.load(open(BASE/"records/assembly.json"))["transform"])
    hv=d["v"]@a[:3,:3].T+a[:3,3]
    hf=d["f"]
    mask=np.load(BASE/"work/head_hair.npy")
    choose=(hv[:,2]<1.022)&(hv[:,2]>.90)
    keep=choose[hf].any(1)
    hf=hf[keep]
    # Class 1 = face, 2 = neck, 3 = hair. The two-class product 2 isolates skin.
    hk=1+2*(mask[keep]>.5).astype(int)
    d=data("body01")
    patch=np.load(BASE/"research/neck/patch.npz")
    bv=d["v"]
    inds=np.argsort(d["ids"])
    k=inds[np.searchsorted(d["ids"][inds],patch["ids"])]
    assert np.array_equal(patch["ids"],d["ids"][k])
    bv[k]=patch["v"]
    bf=d["f"][d["mat"]==22]
    out={}
    cameras={
        "napeL":([448,452,456,460,464,468,472,480,490,504,516],(452,666)),
        "napeR":([1440-i-1 for i in [448,452,456,460,464,468,472,480,490,504,516]],(452,666)),
        "under":([600,660,720,765],(430,582)),
        "low":([735,782,837],(420,585)),
        "jaw":([660,720,780],(504,656)),
        "half_l135":([614,618,622],(665,740)),
        "half_r135":([885,881,877],(665,740))}
    for name,(xs,yr) in cameras.items():
        cam=shots[name]
        pic=np.asarray(Image.open(BASE/f"review/color/{name}.png").convert("RGB")).astype(float)
        z,ij=silhouette(hv,hf,hk,cam,xs,yr)
        z1,ij1=silhouette(bv,bf,np.full(len(bf),2),cam,xs,yr)
        surf=np.where(z>z1,ij,ij1)
        out[name]=[]
        for col,x in enumerate(xs):
            arr=surf[col]
            edges=np.flatnonzero(arr[:-1]*arr[1:]==2)
            for ed in edges:
                y=ed+yr[0]
                # The boundary falls between rows y and y+1. Sample two 3x3 windows
                # centred at y-3 and y+4, then compute Lab delta E 1976, D65.
                off=3
                if not all(arr[ed-off:ed+1]==arr[ed]) or not all(arr[ed+1:ed+off+2]==arr[ed+1]):continue
                above=np.median(pic[y-off-1:y-off+2,x-1:x+2],axis=(0,1))
                below=np.median(pic[y+off:y+off+3,x-1:x+2],axis=(0,1))
                delta=to_lab(above)-to_lab(below)
                # A missing hit on either surface gives None in signed_neck_minus_head_z.
                dz=z1[col,ed:ed+2]-z[col,ed:ed+2]
                front=np.maximum(z[col,ed:ed+2],z1[col,ed:ed+2])
                out[name].append(dict(x=int(x),y=int(y),abs_depth_jump=round(float(abs(front[1]-front[0])),7),
                    signed_neck_minus_head_z=[round(float(q),7) if abs(q)<1 else None for q in dz],above="head" if arr[ed]==1 else "neck",rgb_top=above.astype(int).tolist(),rgb_bottom=below.astype(int).tolist(),dL=round(float(delta[0]),2),dE76=round(float(np.linalg.norm(delta)),2)))
    return out
def tie():
    output={}
    for name in ("under","low","jaw","half_below"):
        cam=shots[name]
        samples={}
        for idx in (8,9):
            d=data(f"body{idx:02d}")
            v=d["v"]
            f=d["f"]
            sample=to_pixel(v,cam)
            if idx==8:
                centre=sample[:,0].mean()
                xs=np.rint(centre+np.arange(-2,3)*0.065*np.ptp(sample[:,0])).astype(int)
                ymin=int(sample[:,1].max()-130)
                ymax=ymin+200
            _,ids=silhouette(v,f,np.full(len(f),idx),cam,xs,(ymin,ymax))
            samples[idx]=ids
        output[name]=[]
        for x,a,b in zip(xs,samples[8],samples[9]):
            if a.any() and b.any():
                y1=int(np.flatnonzero(a).max()+ymin)
                y2=int(np.flatnonzero(b).min()+ymin)
                output[name].append(dict(x=int(x),knot_bottom=y1,tie_top=y2,gap_px=y2-y1-1))
    return output
if __name__=="__main__":
    print(json.dumps({"jaw_projection":seam(),"tie_projection":tie()},ensure_ascii=False,indent=2))
