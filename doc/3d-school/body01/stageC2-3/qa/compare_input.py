"""Offline orthographic comparisons between selected H02 inputs and original mesh.
No exported images or geometry. All masks are transient in-memory measurements.
"""
from pathlib import Path
import json
import numpy as np
from PIL import Image
import check_hand as ch
import input_check as slots

HERE=Path(__file__).resolve().parent
orient={'front':(0,1),'left':(1,-1),'back':(0,-1),'right':(1,1)}

def profile(p,f,nrows,ncols):
    """Triangle intersection with horizontal pixel-center planes; populate interval coverage.
    Input vertices use normalized component span in a camera-aligned frame.
    Never joins disjoint intervals across a finger gap.
    """
    tally=np.zeros((nrows,ncols+1),np.int32)
    y=(1.-p[:,2])*nrows-.5
    for start in range(0,len(f),65000):
        t=f[start:start+65000]
        y3=y[t]
        order=np.argsort(y3,axis=1)
        ids=np.take_along_axis(t,order,axis=1)
        a,b,c=ids.T
        starts=np.ceil(y[a]).astype(int)
        ends=np.ceil(y[c]).astype(int)
        counts=ends-starts
        idx=np.repeat(np.arange(len(t)),counts)
        rows=starts[idx]+np.arange(len(idx))-(counts.cumsum()-counts)[idx]
        above=rows<y[b[idx]]
        i=np.where(above,a[idx],b[idx])
        j=np.where(above,b[idx],c[idx])
        def at(u,v):
            return p[u,:2]+((rows-y[u])/(y[v]-y[u]))[:,None]*(p[v,:2]-p[u,:2])
        x1=at(a[idx],c[idx])[:,0]*nrows+ncols/2-.5
        x2=at(i,j)[:,0]*nrows+ncols/2-.5
        l=np.ceil(np.minimum(x1,x2)).astype(int)
        r=np.ceil(np.maximum(x1,x2)).astype(int)
        keep=r>l
        assert np.all((l>=0)&(r<ncols))
        np.add.at(tally,(rows[keep],l[keep]),1)
        np.add.at(tally,(rows[keep],r[keep]),-1)
    return np.cumsum(tally[:,:-1],axis=1)>0

def bounds(mask):
    left=mask.argmax(axis=1)
    right=mask.shape[1]-mask[:,::-1].argmax(axis=1)
    return left,right

def frame(mask):
    y=np.flatnonzero(mask.any(axis=1))
    return mask[y[0]:y[-1]+1]

def sample(mask,slot):
    l,r=bounds(mask)
    w=r-l
    top=np.arange(len(mask))/len(mask)
    arm=(top>=.07)&(top<=.20)
    center=np.median((l[arm]+r[arm])/2)
    wrist=(top>=.25)&(top<.48)
    minwidth=w[wrist].min()
    res=dict(center_px=float(center),wrist_px=int(minwidth))
    if slot in ('front','back'):
        # Projection opening from first row split. One-pixel boundaries are resolution-dependent.
        width=mask.sum(axis=1)
        start=np.flatnonzero((top>.45)&(width<w))[0]
        res['thumb_web_fraction_from_tip']=float(1-start/len(mask))
    return res

def inspect(p,f):
    selection=slots.measure()['checks']
    uploads=json.loads((HERE.parent/'records'/'uploads.json').read_text())
    assert [(x['view'],x['sha256'],x['http']) for x in uploads]==[(nm,q['sha256'],200) for nm,q in selection.items()]
    report={}
    templates={}
    for slot,(col,sign) in orient.items():
        with Image.open(slots.SOURCE/selection[slot]['file']) as im:
            rgb=np.asarray(im,dtype=np.int16)
        ref=frame(rgb[:,:,0]-rgb[:,:,2]>=0)
        key=(*ref.shape,col)
        if key not in templates:
            templates[key]=profile(p[:,[col,1-col,2]],f,*ref.shape)
        model=templates[key][:,::sign]
        r=sample(ref,slot)
        g=sample(model,slot)
        shift=int(round(r['center_px']-g['center_px']))
        aligned=np.roll(model,shift,axis=1)
        assert not aligned[:,0].any() and not aligned[:,-1].any()
        def iou(a,b):return (a&b).sum()/(a|b).sum()
        a,b=bounds(aligned);x,y=bounds(ref)
        errors=np.r_[abs(a-x),abs(b-y)]
        report[slot]=dict(source_height_px=len(ref),reference=r,model=g,shift_px=shift,
           silhouette_iou=iou(ref,aligned),hand_only_iou=iou(ref[round(.38*len(ref)):],aligned[round(.38*len(ref)):]),
           outer_boundary_horizontal_abs_error_px_median_p95=np.percentile(errors,[50,95]))
    return report

if __name__=='__main__':
    data=json.loads((HERE/'hand_geometry.json').read_text())
    path=HERE.parent/data['file']
    assert ch.sha(path)==data['sha256']
    world,t,n=ch.load_input(path)
    p,span,_=ch.frame(world,data['gltf_dorsal_axis_assumption'],data['gltf_proximal_axis_assumption'])
    checks=inspect(p,t)
    output=HERE/'input_vs_mesh.json'
    txt=json.dumps(ch.compact(checks),indent=2)+'\n'
    if output.exists():
        assert output.read_text()==txt
    else:
        output.write_text(txt)
    print(txt)

