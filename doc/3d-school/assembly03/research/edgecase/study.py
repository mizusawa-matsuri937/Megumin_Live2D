"""Read-only claspL pixel diagnostics from the formal A02/A03 Blender audits.
Crops are for technical inspection only. No review PNG is written here.
"""
from pathlib import Path
import hashlib
import itertools
import json
import numpy as np
from PIL import Image

D=Path(__file__).resolve().parent
A=D.parents[1]
B=A.parent/'assembly02'
PRE='f73b1d00b8d3f320d94a0ebfe388421fa2f1f2ad2d2586502ed872888f423b34'
FIRST='03c4f7338ef0f369c070bf5f2c2f5e54c1ce2efcae9af642393e54ca37f5dc3b'
RECT=(844,1250,1016,1344)
FOCUS=(927,1304,936,1344)
NAME='87  胸扣与垂带 · 左侧'

def load(p):
    return json.loads(p.read_text())

def rect(a,box=RECT):
    x0,y0,x1,y1=box
    return a[y0:y1,x0:x1]

def image(p):
    with Image.open(p) as f:
        return np.asarray(f.convert('RGB'),dtype=np.int16)

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def screen(mask):
    y,x=np.nonzero(mask)
    return {'n':len(y),'inclusive_xyxy':[int(x.min()),int(y.min()),int(x.max()),int(y.max())] if len(x) else None}

def stats(a,b):
    d=np.abs(b-a).max(axis=2)
    m=b.max(axis=2)
    excerpt=rect(b,FOCUS)
    return {'full_black':screen(m==0),'full_near_black':screen(m<=10),
            'full_delta_gt75':screen(d>75),'full_delta_gt35':screen(d>35),
            'full_max_channel_floor':int(m.min()),
            'full_delta_p50_p95_p99_p999_max':np.percentile(d,[50,95,99,99.9,100]).tolist(),
            'focus_maxabs_delta':int(rect(d,FOCUS).max()),'focus_sRGB_median':np.median(excerpt,axis=(0,1)).tolist(),
            'at_930_1334':b[1334,930].tolist()}

def projected_ranges(current):
    a=current['cameras'][NAME]
    cam=np.array(a['m'])
    assert a['type']=='ORTHO' and a['shift']==[0,0]
    k=1344/a['scale']
    x0,y0,x1,y1=FOCUS
    def corners(bounds):
        return np.array(list(itertools.product(*np.asarray(bounds).T)))
    print('Camera scale BU/pixel',1/k)
    # Bound the 2-D rectangle across the entire Y extent of the assembled character.
    mi=min(o['bounds'][0][1]for o in current['objects'].values())
    ma=max(o['bounds'][1][1]for o in current['objects'].values())
    interval=[]
    for u,v,y in itertools.product((x0,x1),(y0,y1),(mi,ma)):
        base=cam[:3,3]+cam[:3,0]*((u-672)/k)+cam[:3,1]*((672-v)/k)
        pt=base+cam[:3,2]*((y-base[1])/cam[1,2])
        interval.append(pt)
    interval=np.array(interval)
    result={}
    for mesh,attrs in current['new_attributes'].items():
        o=next(v for v in current['objects'].values()if v['mesh']==mesh)
        t=np.array(o['matrix'])
        for kattr,details in attrs.items():
            p=corners(details['triangle_local_bounds'])@t[:3,:3].T+t[:3,3]
            view=(p-cam[:3,3])@np.linalg.inv(cam[:3,:3]).T
            uv=view[:,:2]*[k,-k]+672
            lo,hi=uv.min(0),uv.max(0)
            gap=np.maximum(np.maximum(lo-[x1,y1],[x0,y0]-hi),0)
            result[kattr]={'projected_bounds_xyxy':np.r_[lo,hi].tolist(),
                           'min_rect_distance_px':float(np.linalg.norm(gap))}
    return dict(axes='A03 world BU. The orthographic pixel rectangle is conservatively bounded over all object depths.',
                focus_world_bounds=[interval.min(0).tolist(),interval.max(0).tolist()],
                projected_support=result)

def main():
    old=load(B/'qa/reopened.json');fresh=load(A/'qa/reopened.json')
    lamps=load(A/'qa/source_rig.json')
    before=B/'review/color/claspL.png';after=A/'review/color/claspL.png'
    previous=image(before);new=image(after)
    assert sha(before)==PRE and previous.shape==new.shape==(1344,1344,3)
    assert old['cameras'][NAME]==fresh['cameras'][NAME]
    assert lamps['rig']['scenes']==fresh['rig']['scenes']
    tie='C25  |  领带'
    assert old['objects'][tie]==fresh['objects'][tie]
    mesh=fresh['objects'][tie]['mesh'];assert old['meshes'][mesh]==fresh['meshes'][mesh]
    dye=fresh['objects'][tie]['slots']
    assert all(old['materials'][k]==fresh['materials'][k] and
               lamps['rig']['materials'][k]==fresh['rig']['materials'][k] for k in dye)
    failure=image(D/'first-pixels.png')
    bad=failure.max(axis=2)==0
    origin=[RECT[0],RECT[1]]
    where=np.nonzero(bad)
    ux,uy=where[1]+origin[0],where[0]+origin[1]
    report=dict(original=PRE,batch=FIRST,source=sha(after),
        crop_xyxy_exclusive=RECT,focus_xyxy_exclusive=FOCUS,
        verified_tie_mesh=mesh,verified_tie_and_stripe_materials=dye,
        original_image=stats(previous,previous),current_image=stats(previous,new),
        geometry_check=projected_ranges(fresh),
        original_max_channel_range_at_first_black=[int(previous[uy,ux].max(1).min()),int(previous[uy,ux].max(1).max())],
        current_max_channel_range_at_first_black=[int(new[uy,ux].max(1).min()),int(new[uy,ux].max(1).max())],
        current_vs_original_delta_at_first_black_max=int(np.abs(previous[uy,ux]-new[uy,ux]).max()),
        current_vs_first_at_first_black_median=np.median(new[uy,ux],axis=0).tolist())
    assert len(uy)==193
    opposite_a=image(B/'review/color/claspR.png');opposite_b=image(A/'review/color/claspR.png')
    report['opposite_view']=stats(opposite_a,opposite_b)
    report['opposite_view'].pop('at_930_1334')
    for k in ['focus_maxabs_delta','focus_sRGB_median']:
        report['opposite_view'].pop(k)
    if sha(after)==FIRST:
        assert np.array_equal(rect(new),failure)
        assert report['current_image']['full_black']['n']==193
        dest=D/'first.json'
    else:
        dest=D/'repeat.json'
        with Image.open(after) as img:
            img.crop(RECT).resize((688,376),Image.Resampling.NEAREST).save(D/'repeat-inspection.png')
    dest.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    print(dest.name, report['current_image'])
    print(report['geometry_check'])
if __name__=='__main__':
    main()
