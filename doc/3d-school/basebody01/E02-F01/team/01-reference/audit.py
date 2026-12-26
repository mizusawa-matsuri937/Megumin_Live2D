"""E02-F01. Inspect approved pixel samples and exact local mesh silhouettes.

Only short, local arrays are loaded. Reproducibility: Python 3 + Pillow + NumPy.
Pass a candidate NPZ prepared with the same E02 vertex indices for a fresh report.
No Blender, Tripo API or image writes. Measurements are printed as JSON.
"""
from __future__ import annotations
from pathlib import Path
from hashlib import sha256
import json, argparse
import numpy as np
from PIL import Image
import project
from project import F,A,REF,VIEW,V,crossings,projection,errors

def rounded(a,places=4):
    return np.round(np.asarray(a,dtype=float),places).tolist()

def stats(a):
    a=np.asarray(a).ravel()
    if not np.all(np.isfinite(a)):
        raise ValueError("No projected intersection at one or more measurement rays")
    x=np.abs(a)
    return dict(samples=len(x),mae=rounded(x.mean()),p95=rounded(np.percentile(x,95)),maximum=rounded(x.max()))

def digest(p):
    return sha256(p.read_bytes()).hexdigest()

def input_audit():
    p=F.parent/'foot-review/F01.png'
    check=json.loads((F/'records/input.json').read_text())
    a=np.asarray(Image.open(p))
    assert a.shape==(887,1774,3) and digest(p)==check['approved']=='c8a07b15a123f1b693d807f67192aaa70a7a1ce29451df7af6d0aff0dba3cc27'
    out=dict(approved_sha256=digest(p),width=1774,height=887,views={})
    for k,start in [('front',1),('inner',612),('back',1208)]:
        q=F/f'input/{k}.png'
        b=np.asarray(Image.open(q)).astype('i')
        assert digest(q)==check[k]['sha256'] and np.array_equal(a[:,start:start+566],b)
        mask=(b[:,:,0]-b[:,:,2]>19)&(b[:,:,0]>100)
        assert np.array_equal(REF[k+'_mask'],mask)
        rows=np.arange(887)
        left=mask.argmax(1)
        right=566-mask[:,::-1].argmax(1)
        assert np.array_equal(REF[k+'_row'][mask.any(1)],np.c_[left,right-1][mask.any(1)])
        top=mask.argmax(0)
        bottom=887-mask[::-1].argmax(0)
        assert np.array_equal(REF[k+'_col'][mask.any(0)],np.c_[top,bottom-1][mask.any(0)])
        w=right-left
        data={}
        for label,l,r,choose in [('upper',35,300,np.argmax),('narrow',400,570,np.argmin),('joint',570,650,np.argmax),('lower',720,790,np.argmax)]:
            j=int(choose(w[l:r]))+l
            data[label]=dict(first_row=j,extent_inclusive=[int(left[j]),int(right[j])-1],width=int(w[j]))
        out['views'][k]=dict(x_offset=start,sha256=digest(q),pixel_identical=True,mask_identical=True,
                        width_extrema_px=data,final_row=int(rows[mask.any(1)].max()))
    # Triangle inequality gives a pixelwise lower bound for two opposite horizontal views
    # with the same scale and the existing origin offsets. This does not apply to elevated cameras.
    f=REF['front_row'][42:650].astype(float)+[0,1]-278.5
    b=283.5-(REF['back_row'][40:648].astype(float)+[0,1])[:,::-1]
    out['level_calf_pair']=dict(front_rows_inclusive=[42,649],back_rows_inclusive=[40,647],
                  absolute_error_lower_bound_px=rounded(np.abs(f-b).mean()/2),
                  mean_abs_width_difference_px=rounded(np.abs(np.diff(f-b)).mean()))
    return out

def outline(k,angle,v):
    rows,e,xs,low=errors(k,angle,v=v)
    return dict(pitch_degrees=angle,x_pivot_BU=VIEW[k][3]*.001,origin_px=list(VIEW[k][:2]),
                rows_inclusive=[int(rows.min()),int(rows.max())],row_abs_error_px=stats(e),
                lower_foot_rows_abs_error_px=stats(e[rows>=650]),floor_rows_abs_error_px=stats(e[rows>=780]),
                sole_columns_inclusive=[int(xs.min()),int(xs.max())],sole_columns_abs_error_px=stats(low))

def dorsal(v):
    # Use the forefoot envelope below 0.070 BU, ignoring the cut shin above it.
    u,h=projection('inner',v=v)
    x=np.arange(31,97)
    cols=96+4*x
    E=project.E
    edges=E[v[E,2].max(1)<70]
    high=crossings(u,h,cols+.5,edges)[:,0]
    target=REF['inner_mask'][520:,cols].argmax(0)+520
    delta=high-target
    m=(x>=42)&(x<=68)
    return dict(local_x_001BU=x.tolist(),measured_z_001BU=rounded((794.5-high)/4),
                target_z_001BU=rounded((794.5-target)/4),target_minus_model_001BU=rounded(delta/4),
                mid_dorsal_x42_to_68_abs_error_px=stats(delta[m]),
                mid_dorsal_x42_to_68_mean_deficit_001BU=rounded(np.mean(delta[m])/4))

def heel(v,angle):
    # Isolate the heel width in the rear view. The target silhouette includes the forefoot as
    # well above row 785, so those mixed rows are deliberately excluded.
    u,h=projection('back',angle,v=v)
    rows=np.arange(786,796)
    E=project.E
    edges=E[v[E,0].max(1)<32]
    heel=crossings(h,u,rows+.5,edges)
    target=REF['back_row'][rows].astype(float)+[0,1]
    return dict(pitch_degrees=angle,rows=rows.tolist(),model_width_px=rounded(np.diff(heel).ravel()),
                reference_width_px=np.diff(target).ravel().astype(int).tolist(),edge_errors_px=stats(heel-target))

def toe_bottom(v,angle):
    # Sample the visible contour, including portions of the ball that can project below a digit.
    u,h=projection('front',angle,v=v)
    xs=np.array([228,270,300,327,351])
    bottom=crossings(u,h,xs+.5)[:,1]
    target=REF['front_col'][xs,1]+1
    return dict(pitch_degrees=angle,columns=xs.tolist(),reference_bottom_edge=target.tolist(),
                model_bottom_edge=rounded(bottom),error_px=stats(bottom-target))

def darkness(filename):
    # Engineering check of dark seam widths. This includes illumination, not just mesh gaps.
    img=np.asarray(Image.open(filename))
    assert img.shape[:2]==(887,566)
    g=img[:,:,1]
    res=[]
    for x in (253,285,315,340):
        yy=np.arange(763,793,5)
        zone=g[yy,x-6:x+6]
        res.append(dict(search_center=x,median_dark_pixels=float(np.median(np.sum(zone<175,axis=1))),
                        median_min_G=float(np.median(np.min(zone,axis=1)))))
    return res

def compare(v,front,back):
    assert v.shape==V.shape and np.isfinite(v).all()
    return dict(horizontal={k:outline(k,0.,v) for k in VIEW},
                elevated={k:outline(k,angle,v) for k,angle in [('front',front),('back',back)]},
                dorsal=dorsal(v),rear_heel=[heel(v,a) for a in (0.,back)],
                forefoot_projection=[toe_bottom(v,a) for a in (0.,front)])

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--candidate',type=Path,help="local left-foot NPZ containing v in world BU, E02 ordering")
    ap.add_argument('--key',default='v')
    ap.add_argument('--front',type=float,default=1.25)
    ap.add_argument('--back',type=float,default=2.25)
    args=ap.parse_args()
    candidate=args.candidate or F/'work/fitL.npz'
    data=np.load(candidate)
    if 'f' in data: project.E=project.edge_table(data['f'])
    v=data[args.key].astype(float)*1000-[0,66.7,18]
    result=dict(reference=input_audit(),mesh_file=candidate.name,mesh_sha256=digest(candidate),
                pixel_scale_BU=.00025,local_origin_BU=[0,.0667,.018],projection=compare(v,args.front,args.back))
    if not args.candidate:
        result['view_trials']={k:[dict(pitch=rounded(t),**{f:res[f]['mae'] for f in
             ('row_abs_error_px','lower_foot_rows_abs_error_px','floor_rows_abs_error_px','sole_columns_abs_error_px')})
             for t in np.arange(0,4.51,.25) for res in [outline(k,t,v)]] for k in ['front','back']}
        result['front_dark_seams']={p:darkness(F/p) for p in ('input/front.png','work/raw_front.png','work/fit_front.png')}
    print(json.dumps(result,ensure_ascii=False,indent=1,allow_nan=False))

if __name__=='__main__':
    main()
