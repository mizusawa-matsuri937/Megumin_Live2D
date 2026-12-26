"""Supplementary measurement of candidate NPZ samples on the same E02 left triangle layout."""
import argparse, io, sys, hashlib, json, re
from pathlib import Path
import numpy as np
from sections import root,here,profile,slice_mesh,local
from topology import topo

def snapshot(file,key):
    path=file.resolve()
    assert path.is_relative_to(root)
    raw=path.read_bytes()
    with np.load(io.BytesIO(raw),allow_pickle=False) as d: value=d[key]
    meta={'file':str(path.relative_to(root)),'sha256':hashlib.sha256(raw).hexdigest(),'array':key}
    return value,meta

def measure(v,f,ref):
    assert v.shape==(22385,3) and np.isfinite(v).all()
    v=local(v)
    xs=ref['x_mBU']
    low,high=profile(v,f,xs)
    reports={}
    for start,end in [(36,42),(42,60),(60,75),(75,90),(90,97)]:
        segment=(xs>=start)&(xs<=end)
        part={}
        for contour,arr in [('top',high),('sole',low)]:
            delta=(arr[segment]-ref['ref_'+contour][segment])*4
            part[contour]={'signed_px':float(delta.mean().round(4)),'mae_px':float(np.abs(delta).mean().round(4)),
                           'maximum_px':float(np.abs(delta).max().round(4))}
        reports[f'{start}-{end}']=part
    loops=slice_mesh(v,f)
    samples={}
    for x in [85.,86.,87.,88.,90.,92.,94.,96.]:
        rings=loops[x]
        samples[x]={'count':len(rings),'y_gap_mBU':[float(c['gap_y_to_previous'].round(5)) for c in rings[1:]],
                    'width_mBU':[float(c['width'].round(5)) for c in rings],
                    'height_mBU':[float(c['height'].round(5)) for c in rings]}
    topology={t:topo(f,v[:,0]>t) for t in [68.,85.,88.,92.,96.]}
    return dict(inner_column_px=reports,sections=samples,subcomplex_x_gt_mBU=topology)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('mesh',type=Path,help='Left E02 sample NPZ, v = 22385 same-order world BU coordinates')
    p.add_argument('--out',default='candidate',help='filename stem, in team/02-source only')
    p.add_argument('--offset',action='append',nargs=2,metavar=('FILE','WEIGHT'),default=[],help='NPZ left delta array L')
    args=p.parse_args()
    assert re.fullmatch('[A-Za-z0-9_-]+',args.out)
    v,src=snapshot(args.mesh,'v'); sources=[src]
    d=np.zeros_like(v,dtype='d')
    for name,w in args.offset:
        value,s=snapshot(Path(name),'L')
        d+=float(w)*value.astype('d')
        sources.append({**s,'weight':float(w)})
    v=(v.astype('d')+d).astype('f')
    f,source=snapshot(root/'work/L.npz','f')
    ref=np.genfromtxt(here/'profile.csv',delimiter=',',names=True)
    result=dict(scope='局部左足，使用 E02 提取时三角划分。仅作候选比较。mBU=0.001 BU，内侧列比较以原图像素计，正值表示几何高于参考。横向间隙不代表曲面净距。',
                input=sources,triangles=source,**measure(v,f,ref))
    target=here/('compare_'+args.out+'.json')
    target.write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
    print(target.name)
    print([(n,values['top']['mae_px']) for n,values in result['inner_column_px'].items()])
    print([(t,v['boundary_rings'],v['components'],v['combinatorial_genus']) for t,v in result['subcomplex_x_gt_mBU'].items()])
if __name__=='__main__':main()
