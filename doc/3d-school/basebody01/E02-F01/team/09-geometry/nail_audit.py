"""Check F01's continuous local nail parameter fields, independently for each digit.

All coordinates come from local NPZ files. This does not touch UVMap or E02 Atlas.
The conservative support test includes a small halo outside the shader's border.
"""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import re

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
EXPONENT = 2.71
HALO = 1.16


def components(f):
    graph = {}
    for a,b,c in f.tolist():
        for u,v in [(a,b),(b,c),(c,a)]:
            graph.setdefault(u,set()).add(v)
            graph.setdefault(v,set()).add(u)
    count=0
    while graph:
        stack=[next(iter(graph))]
        count+=1
        while stack:
            stack.extend(graph.pop(stack.pop(),()))
    return count


def overlaps(xy):
    """2D positive-area overlap via bounding boxes and all six edge halfspaces.

    Input faces have consistent positive winding. Direct boundary adjacency
    produces zero side values, not an overlap. Arrays are binary32 coordinates
    promoted to double before products. Numerical tolerance is 1.e-14 in
    doubled parameter-space area.
    """
    lo=xy.min(1)
    hi=xy.max(1)
    hits=0
    candidates=0
    for start in range(0,len(xy),64):
        width=min(64,len(xy)-start)
        ids=np.arange(start,start+width)[:,None]
        keep=ids<np.arange(len(xy))
        for axis in [0,1]:
            keep &= ((hi[ids,axis]>lo[:,axis]) & (lo[ids,axis]<hi[:,axis]))
        ai,bi=np.nonzero(keep)
        if not len(ai):
            continue
        a,b=xy[ai+start],xy[bi]
        candidates+=len(a)
        possible=np.ones(len(a),dtype=bool)
        for ref,other in [(a,b),(b,a)]:
            edge=np.roll(ref,-1,axis=1)-ref
            d=other[:,None,:,:]-ref[:,:,None,:]
            side=edge[:,:,None,0]*d[:,:,:,1]-edge[:,:,None,1]*d[:,:,:,0]
            possible &= (side.max(axis=2)>1.e-14).all(axis=1)
        hits+=int(possible.sum())
    return candidates,hits


def evaluate(label,side):
    src=ROOT/'work'/f'{label}{side}.npz'
    with np.load(ROOT/'work'/f'{side}.npz',allow_pickle=False) as base, np.load(src,allow_pickle=False) as data:
        f=data['f'] if 'f' in data else base['f']
        p=(base['parent']-648)//92
        uvw=data['uvw']
        if not np.isfinite(uvw).all() or uvw.shape!=base['v'].shape:
            raise ValueError('Bad parameter channel')
        out=dict(source=src.name,triangles='reopened' if 'f' in data else 'original E02',
                 uvw_sha256=hashlib.sha256(np.ascontiguousarray(uvw)).hexdigest(),
                 mesh_sha256=hashlib.sha256(np.ascontiguousarray(data['v'])).hexdigest())
    pts=uvw[f].astype('d')
    low,high=pts.min(axis=1),pts.max(axis=1)
    # Interval enclosure of all points with r < HALO and positive gate:
    # each point in a triangle lies in the closed box of its three corners.
    nearest=np.maximum(np.maximum(low,-high),0.)[:,:2]
    enabled=((nearest**EXPONENT).sum(axis=1)<=HALO**EXPONENT) & (high[:,2]>0)
    avg=pts.mean(1)
    core=(np.sum(abs(avg[:,:2])**EXPONENT,axis=1)<1) & (avg[:,2]>.5)
    out['gate_valid']=bool(np.all((uvw[:,2]>=0)&(uvw[:,2]<=1)))
    out['leak_outside_digits']=int(np.count_nonzero(enabled&((p<0)|(p>=5))))
    out['separate_supports']=components(f[enabled])
    out['ok']=out['gate_valid'] and out['leak_outside_digits']==0 and out['separate_supports']==5
    out['toes']=[]
    for j in range(5):
        sel=enabled&(p==j)
        vertices=f[sel]
        tri=pts[sel,:,:2]
        if not len(tri):
            out['toes'].append(dict(digit=j+1,ok=False,empty=True))
            out['ok']=False
            continue
        if side=='R':
            tri=tri[:,::-1,:]
        u,v,w=tri.transpose(1,0,2)
        signs=(v[:,0]-u[:,0])*(w[:,1]-u[:,1])-(v[:,1]-u[:,1])*(w[:,0]-u[:,0])
        faces=tri.copy()
        faces[signs<0]=faces[signs<0,::-1,:]
        screened,hits=overlaps(faces)
        groups=components(vertices)
        nt=int(np.sum(core&(p==j)))
        bad=int(np.count_nonzero(signs<=0))
        item=dict(digit=j+1,possible_triangles=len(tri),core_centroids=nt,
                  support_components=groups,nonpositive_jacobian=bad,minimum_jacobian=float(signs.min()),
                  box_pairs=screened,positive_area_overlap_pairs=hits,
                  ok=groups==1 and nt>0 and bad==0 and hits==0)
        out['toes'].append(item)
        out['ok'] &= item['ok']
    return out


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('label')
    label=ap.parse_args().label
    if not re.fullmatch('[a-zA-Z0-9_-]+',label):
        ap.error('expected a plain candidate name')
    same_edge=np.array([[[0,0],[1,0],[0,1]],[[0,1],[1,0],[1,1]]],float)
    assert overlaps(same_edge)[1]==0
    assert overlaps(same_edge[[0,0]])[1]==1
    assert overlaps(np.array([same_edge[0],same_edge[1]-.25]))[1]==1
    report={s:evaluate(label,s) for s in 'LR'}
    report.update(exponent=EXPONENT,outer_radius=HALO,area2_tolerance=1.e-14,
        ok=all(report[s]['ok'] for s in 'LR'),
        scope='按单趾检查 F01 parameter 保守支持区的方向、额外覆盖和连通性。不同脚趾的局部坐标可重复。此项不替代原有 UV 通道及渲染核查。')
    (HERE/(label+'-nails.json')).write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n')
    for s in 'LR':
        r=report[s]
        print(s, r['ok'], r['separate_supports'], [(q.get('possible_triangles'),q.get('nonpositive_jacobian'),q.get('positive_area_overlap_pairs')) for q in r['toes']])
    raise SystemExit(0 if report['ok'] else 1)
