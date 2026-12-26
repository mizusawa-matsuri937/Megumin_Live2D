"""R1, independent patches and mixed local round trip. Read-only inputs, numeric report."""
import argparse
import hashlib
import json
import sys
from pathlib import Path
import numpy as np
from PIL import Image
from measure import HERE,F01,read,raster,summarize,trace
from nail import refine
sys.path.append(str(F01/'team/09-geometry'))
from nail_audit import overlaps,components

R=F01/'continuation'
def digest(a):
    return hashlib.sha256(np.ascontiguousarray(a)).hexdigest()

def audit(d,uv,s):
    """Repeat the R1 conservative per-toe support test on the actual local triangles."""
    f=d['f']
    pts=uv[f].astype(float)
    lo,hi=pts.min(1),pts.max(1)
    support=((np.maximum(np.maximum(lo,-hi),0)[:,:2]**2.71).sum(1)<=1.16**2.71)&(hi[:,2]>0)
    p=(d['parent']-648)//92
    assert ((p[support]>=0)&(p[support]<5)).all()
    assert components(f[support])==5
    assert np.all((uv[:,2]>=0)&(uv[:,2]<=1)) and np.isfinite(uv).all()
    stats=[]
    for j in range(5):
        region=support&(p==j)
        tri=pts[region,:,:2]
        if s=='R':tri=tri[:,::-1,:]
        a,b,c=tri.transpose(1,0,2)
        signs=(b[:,0]-a[:,0])*(c[:,1]-a[:,1])-(c[:,0]-a[:,0])*(b[:,1]-a[:,1])
        assert np.all(signs>0) and components(f[region])==1
        screened,bad=overlaps(tri)
        assert bad==0
        stats.append(dict(digit=j+1,triangles=int(region.sum()),jacobian_min=float(signs.min()),
                          box_pairs=screened,positive_overlap=bad))
    return stats

def patch(d,variant,s):
    with np.load(HERE/f'{variant}{s}.npz',allow_pickle=False) as z:
        p={k:z[k] for k in z.files}
    assert sorted(p)==['delta','nail','uvw']
    for k,v in refine(d,variant).items():
        assert v.shape==d['v'].shape and p[k].dtype==v.dtype==np.float32
        assert np.array_equal(p[k],v) and np.isfinite(v).all()
    assert not p['delta'].any()
    assert np.array_equal(p['uvw'][:,2],d['uvw'][:,2])
    extra=np.unique(d['f'][(d['parent']-648)//92!=0])
    for key in ['uvw','nail']:
        assert np.array_equal(p[key][extra],d[key][extra])
    return p

def panels(path):
    """Samples of the render in the original F01 plate coordinate system."""
    out={}
    for k in ['front','inner']:
        src=path/(k+'.png')
        with Image.open(src) as im:a=np.asarray(im)[:,:,:3]
        scale=a.shape[1]//566
        assert scale and a.shape[:2]==(887*scale,566*scale)
        # Sample only. Never save any altered picture.
        y=a.reshape(887,scale,566,scale,3).mean((1,3))@np.array([.2126,.7152,.0722])
        stats=dict(file=str(src.relative_to(F01)),sha256=hashlib.sha256(src.read_bytes()).hexdigest(),
                   render_scale=scale)
        if k=='front':
            p=y[754:778,220:236].mean(axis=1)
            stats['upper_dark_row']=754+int(np.argmin(p[:13]))
            stats['lower_dark_row']=768+int(np.argmin(p[14:]))
        else:
            # Deepest-in-image local dark line with a 3-level luminance valley.
            # May merge with contour near grazing directions, hence heuristic only.
            data=y[:,485:495]
            v=.5*(data[754:770]+data[758:774])-data[756:772]
            m=(v>=3)&(data[755:771]>=data[756:772])&(data[757:773]>=data[756:772])
            idx=np.where(m,np.arange(756,772)[:,None],0).max(0)
            stats['lowest_dark_rows_x485_494']=idx.tolist()
            stats['median_lowest_dark_row']=float(np.median(idx[idx>0]))
        out[k]=stats
    return out

def side_report(s,label):
    d=read(s)
    p={t:patch(d,t,s) for t in ['nail','round']}
    models={'R1':d,**{t:{**d,**a} for t,a in p.items()}}
    path=R/'work'/f'{label}{s}.npz'
    with np.load(path,allow_pickle=False) as z:
        c={k:z[k] for k in ['v','f','parent','nail','uvw']}
    models[label]=c
    for k in ['nail','uvw']:assert np.array_equal(c[k],p['round'][k])
    assert np.array_equal(c['parent'],d['parent'])
    digit=np.unique(c['f'][(c['parent']-648)//92==0])
    target=digit[c['uvw'][digit,2]>0]
    assert np.array_equal(d['v'][target],c['v'][target])
    checks={}
    for t,m in models.items():
        stats=audit(m,m['uvw'],s)
        checks[t]=dict(digest={k:digest(m[k]) for k in ['v','f','uvw','nail']},
                       uvw_changed=int(np.count_nonzero((m['uvw']!=d['uvw']).any(1))),
                       nail_changed=int(np.count_nonzero((m['nail']!=d['nail']).any(1))),
                       digit1_gated_points=len(target),digit1_gated_movement_BU=0.,
                       parameter_audit=stats,views={})
    for view in ['front','inner','top']:
        g=raster(d,s,view,64)
        for t,m in models.items():
            if t==label:g=raster(m,s,view,64)
            checks[t]['views'][view]=summarize(g,m['uvw'])
        del g
    a=checks['R1']['views']
    for t in ['nail','round',label]:
        b=checks[t]['views']
        assert b['inner']['wide_px']>a['inner']['wide_px']
        assert b['inner']['area_px2']>a['inner']['area_px2']
        assert abs(b['front']['height_px']-a['front']['height_px'])<.25
        assert all(abs(b['top'][k]-a['top'][k])<=1 for k in ('height_px','width_px'))
    return checks

def cross_view(label):
    def luminance(k):
        with Image.open(F01/'input'/(k+'.png')) as im:
            return np.asarray(im)[:,:,:3]@np.array([.2126,.7152,.0722])
    a,b=luminance('inner'),luminance('front')
    samples=[(x,767+int(np.argmin(a[767:772,x]))) for x in range(473,489)]
    left=[211+int(np.argmin(b[y,211:217])) for y in range(769,775)]
    with np.load(R/'work'/f'{label}L.npz',allow_pickle=False) as z:
        rows=trace(dict(v=z['v'],f=z['f']),samples)
    return dict(reference_front_direct_dark_cols_y769_774=left,inner_to_front=rows,
                visible_count=sum(s['visible'] for s in rows))

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('label',nargs='?',default='chosen',choices=['chosen','reopen'])
    parser.add_argument('--mesh-only',action='store_true')
    opt=parser.parse_args()
    tag=opt.label
    report={'scope':'Read-back local triangles. Field contour at r=0.992, gate>0.5. Four px per 0.001 BU, 16 samples per axis per reference pixel. Top uses the studio viewing direction and the same physical scale. Wide length counts columns at least two px deep. Pixel diagnostics use raw luminance. Full body excluded.'}
    for s in 'LR':
        report[s]=side_report(s,tag)
        for t,q in report[s].items():
            v=q['views']
            print(s,t,*[round(float(z),4) for z in (v['inner']['area_px2'],v['inner']['wide_px'],v['inner']['width_px'],v['front']['height_px'],v['top']['width_px'],v['top']['height_px'])])
    paths={'F01':F01/'input','r1match':R/'review/r1match','mix':R/'work/tests/mix','chosen':R/'work/tests/chosen'}
    if tag=='reopen' and not opt.mesh_only:paths['reopen']=R/'review/color'
    if opt.mesh_only:paths={}
    report['mesh_only']=opt.mesh_only
    report['renders']={k:panels(v) for k,v in paths.items()}
    print('render',[(k,v['front']['upper_dark_row'],v['front']['lower_dark_row'],v['inner']['median_lowest_dark_row']) for k,v in report['renders'].items()])
    if not opt.mesh_only:report['cross_view']=cross_view(tag)
    report['ok']=True
    (HERE/(tag+('-mesh' if opt.mesh_only else '')+'.json')).write_text(json.dumps(report,indent=2,ensure_ascii=False,allow_nan=False)+'\n')
